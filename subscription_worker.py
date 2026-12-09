"""Single-consumer lesson queue for a private ChatGPT-subscription pilot.

Run beside the existing backend. No ChatGPT credentials are exposed to the web
backend, and no integration credentials are inherited by the model subprocess.
"""
import asyncio
import logging
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import quote, urlparse

import httpx
from sqlalchemy import or_, select

from app.analysis.service import AnalysisService
from app.analysis.subscription_client import CodexJsonClient
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import Lesson, ZoomToken
from app.telegram.lesson_reports import send_lesson_report
from app.telegram.notifier import TelegramBotNotifier

LOGGER = logging.getLogger('subscription-worker')


def now():
    return datetime.now(UTC)


def aware(value):
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


class TranscriptPending(Exception):
    pass


class ZoomSource:
    def __init__(self, session, settings, transport=None):
        self.session = session
        self.settings = settings
        self.transport = transport

    async def download(self, lesson):
        token = self.session.scalar(select(ZoomToken).where(ZoomToken.user_id == lesson.teacher_user_id))
        if token is None:
            raise RuntimeError('Для преподавателя нужно заново подключить Zoom.')
        async with httpx.AsyncClient(timeout=45, transport=self.transport) as client:
            if aware(token.expires_at) <= now() + timedelta(seconds=90):
                secret = self.settings.zoom_client_secret
                if not self.settings.zoom_client_id or secret is None:
                    raise RuntimeError('Не настроены параметры подключения Zoom.')
                response = await client.post(
                    'https://zoom.us/oauth/token',
                    auth=(self.settings.zoom_client_id, secret.get_secret_value()),
                    data={'grant_type': 'refresh_token', 'refresh_token': token.refresh_token},
                )
                if response.status_code != 200:
                    raise RuntimeError(f'Zoom не обновил подключение (HTTP {response.status_code}).')
                data = response.json()
                token.access_token = data['access_token']
                token.refresh_token = data['refresh_token']
                token.expires_at = now() + timedelta(seconds=int(data.get('expires_in', 3600)))
                self.session.commit()
            identifier = lesson.meeting_uuid or lesson.meeting_id
            encoded = quote(identifier, safe='')
            if identifier.startswith('/') or '//' in identifier:
                encoded = quote(encoded, safe='')
            headers = {'Authorization': 'Bearer ' + token.access_token}
            response = await client.get('https://api.zoom.us/v2/meetings/' + encoded + '/recordings', headers=headers)
            if response.status_code == 404:
                raise TranscriptPending()
            if response.status_code != 200:
                raise RuntimeError(f'Zoom не вернул запись урока (HTTP {response.status_code}).')
            data = response.json()
            # A meeting ID can point to the newest recurring instance: never use another lesson.
            if data.get('uuid') and lesson.meeting_uuid and data['uuid'] != lesson.meeting_uuid:
                raise RuntimeError('Zoom вернул другую запись конференции.')
            transcript = next((item for item in data.get('recording_files', [])
                               if item.get('file_type') == 'TRANSCRIPT'
                               and item.get('status', 'completed') == 'completed'), None)
            if transcript is None or not transcript.get('download_url'):
                raise TranscriptPending()
            address = transcript['download_url']
            parsed = urlparse(address)
            host = (parsed.hostname or '').lower()
            if parsed.scheme != 'https' or not (host.endswith('.zoom.us') or host.endswith('.zoom.com')):
                raise RuntimeError('Zoom вернул неподдерживаемый адрес расшифровки.')
            response = await client.get(address, headers=headers, follow_redirects=True)
            if response.status_code != 200:
                raise RuntimeError(f'Не удалось скачать расшифровку (HTTP {response.status_code}).')
            text = response.text
            if not text.strip() or len(text) > 250_000:
                raise RuntimeError('Расшифровка пуста или превышает размер для тестового режима.')
            return text


def split_message(text, limit=3500):
    while len(text) > limit:
        end = text.rfind('\n', 0, limit + 1)
        if end <= 0:
            end = limit
        yield text[:end]
        text = text[end:].lstrip('\n')
    if text:
        yield text


class Processor:
    def __init__(self, session, settings, source=None, llm=None, notifier=None):
        self.session = session
        self.settings = settings
        self.source = source or ZoomSource(session, settings)
        self.llm = llm or CodexJsonClient()
        self.notifier = notifier or TelegramBotNotifier(settings)

    async def process(self, lesson):
        if lesson.analysis is None:
            if not lesson.transcript:
                lesson.transcript = await self.source.download(lesson)
                self.session.commit()
            settings = self.settings.model_copy(update={'openai_model': 'codex-subscription'})
            await AnalysisService(self.session, settings, llm_client=self.llm).analyze_lesson(lesson.id)
        await send_lesson_report(self.notifier, lesson.teacher.telegram_user_id, lesson.analysis)
        admin = self.settings.telegram_admin_id
        if admin and admin != lesson.teacher.telegram_user_id and self.settings.allows_admin_report_copy(
            lesson.teacher.telegram_user_id,
        ):
            try:
                for chunk in split_message(lesson.analysis.teacher_report):
                    await self.notifier.send_message(admin, chunk)
            except Exception:
                LOGGER.warning('Admin copy could not be delivered for lesson %s', lesson.id)
        lesson.transcript = None
        lesson.transcript_download_url = None
        lesson.processing_status = 'completed'
        lesson.processing_error = None
        self.session.commit()


def next_lesson(session):
    retry_cutoff = now() - timedelta(minutes=2)
    stale_cutoff = now() - timedelta(minutes=20)
    return session.scalar(select(Lesson).where(or_(
        Lesson.processing_status == 'pending',
        (Lesson.processing_status.in_(['waiting_transcript', 'retrying'])) & (Lesson.updated_at <= retry_cutoff),
        (Lesson.processing_status.in_(['subscription_processing', 'analyzed'])) & (Lesson.updated_at <= stale_cutoff),
    )).order_by(Lesson.id).limit(1))


async def tick(session, settings, processor=None):
    lesson = next_lesson(session)
    if lesson is None:
        return False
    lesson_id = lesson.id
    match = re.match(r'Попытка (\d+)/5:', lesson.processing_error or '')
    attempt = int(match.group(1)) + 1 if match else 1
    lesson.processing_status = 'subscription_processing'
    lesson.updated_at = now()
    session.commit()
    try:
        await (processor or Processor(session, settings)).process(lesson)
        LOGGER.info('Lesson %s completed', lesson_id)
    except TranscriptPending:
        session.rollback()
        lesson = session.get(Lesson, lesson_id)
        overdue = now() - aware(lesson.created_at) > timedelta(hours=24)
        lesson.processing_status = 'failed' if overdue else 'waiting_transcript'
        lesson.processing_error = 'Zoom ещё не подготовил расшифровку урока.'
        lesson.updated_at = now()
        session.commit()
    except Exception as error:
        session.rollback()
        lesson = session.get(Lesson, lesson_id)
        lesson.processing_status = 'failed' if attempt >= 5 else 'retrying'
        # Never persist raw HTTP exceptions or subprocess output containing credentials or transcript text.
        if isinstance(error, RuntimeError):
            message = str(error)
        else:
            message = 'Временная ошибка обработки. Подробности скрыты для защиты данных.'
        lesson.processing_error = f'Попытка {attempt}/5: {message}'
        lesson.updated_at = now()
        session.commit()
        LOGGER.warning('Lesson %s deferred; error type %s', lesson_id, type(error).__name__)
    return True


async def main():
    settings = get_settings()
    if settings.openai_api_key:
        raise RuntimeError('This worker is for ChatGPT subscription mode only.')
    while True:
        try:
            with SessionLocal() as session:
                worked = await tick(session, settings)
            await asyncio.sleep(2 if worked else 10)
        except Exception as error:
            LOGGER.error('Queue iteration failed: %s', type(error).__name__)
            await asyncio.sleep(30)


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(name)s %(levelname)s %(message)s')
    logging.getLogger('httpx').setLevel(logging.WARNING)
    asyncio.run(main())
