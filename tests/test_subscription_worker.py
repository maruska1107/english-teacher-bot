import json
from datetime import timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.analysis import subscription_client
from app.core.config import Settings
from app.db.base import Base
from app.models import LearningProfile, Lesson, User, ZoomToken
from subscription_worker import Processor, TranscriptPending, ZoomSource, now, split_message, tick


def fixtures():
    engine = create_engine('sqlite+pysqlite:///:memory:')
    Base.metadata.create_all(engine)
    session = Session(engine, expire_on_commit=False)
    user = User(telegram_user_id=1001, role='teacher', is_active=True)
    other = User(telegram_user_id=2002, role='teacher', is_active=True)
    session.add_all([user, other])
    session.flush()
    for teacher, access in [(user, 'own-access'), (other, 'other-access')]:
        session.add(ZoomToken(user_id=teacher.id, zoom_account_id=str(teacher.id),
                              zoom_user_id=str(teacher.id), access_token=access,
                              refresh_token=access + '-refresh', expires_at=now() - timedelta(hours=1)))
    lesson = Lesson(teacher_user_id=user.id, meeting_id='123456789', meeting_uuid='/abc//123==',
                    processing_status='pending')
    session.add(lesson)
    session.commit()
    return session, lesson, Settings(app_env='test', telegram_bot_token='test-token',
                                     zoom_client_id='client', zoom_client_secret='secret',
                                     telegram_admin_id=1001)


class LLM:
    calls = 0

    async def complete_json(self, prompt):
        self.calls += 1
        return json.dumps({'summary': 'Практика Past Simple', 'strengths': ['Активность'],
                           'mistakes': [{'quote': 'I go yesterday', 'correction': 'I went yesterday',
                                         'explanation': 'Используйте прошедшее время.'}],
                           'vocabulary': ['travel'], 'homework': ['Пять предложений'],
                           'teacher_recommendations': ['Повторить went'], 'student_message': 'Повторите слова.'})


class Source:
    async def download(self, lesson):
        return 'Teacher: What did you do? Student: I go yesterday.'


class Notifier:
    def __init__(self):
        self.messages = []

    async def send_message(self, chat_id, text, *, parse_mode=None):
        self.messages.append((chat_id, text))

    async def send_webapp_button(self, chat_id, text, button_text, url, *, parse_mode=None):
        self.messages.append((chat_id, text, button_text, url, parse_mode))


async def test_subscription_pipeline_saves_result_notifies_owner_once_and_clears_source():
    session, lesson, settings = fixtures()
    llm, notifier = LLM(), Notifier()
    processor = Processor(session, settings, source=Source(), llm=llm, notifier=notifier)
    assert await tick(session, settings, processor)
    assert lesson.processing_status == 'completed'
    assert lesson.analysis.model == 'codex-subscription'
    assert llm.calls == 1
    assert len(notifier.messages) == 1  # Same teacher/admin must not get duplicate copies.
    assert notifier.messages[0][0] == 1001
    assert 'went' in notifier.messages[0][1]
    assert lesson.transcript is None
    assert lesson.transcript_download_url is None
    assert not await tick(session, settings, processor)


async def test_public_teachers_report_stays_in_the_teachers_chat():
    session, lesson, settings = fixtures()
    settings = settings.model_copy(update={"public_teacher_registration_enabled": True, "telegram_admin_id": 9900})
    capture = Notifier()
    processor = Processor(session, settings, source=Source(), llm=LLM(), notifier=capture)

    assert await tick(session, settings, processor)
    assert lesson.processing_status == "completed"
    assert [message[0] for message in capture.messages] == [1001]


async def test_teacher_report_has_review_button_on_the_same_message_for_a_linked_lesson():
    session, lesson, settings = fixtures()
    lesson.learning_profile = LearningProfile(
        teacher_user_id=lesson.teacher_user_id, name='Speaking B1', profile_type='group',
    )
    session.commit()
    notifier = Notifier()
    processor = Processor(session, settings, source=Source(), llm=LLM(), notifier=notifier)

    assert await tick(session, settings, processor)

    [(chat_id, report, button, url, parse_mode)] = notifier.messages
    assert (chat_id, button, parse_mode) == (1001, 'Проверить урок', 'HTML')
    assert report.startswith('<b>Отчёт по уроку готов</b>\n\nSpeaking B1\n\n<b>Тема</b>\n')
    assert report.endswith('Пять предложений')
    assert url == f'https://englishtutorai.ru/teacher/cards?lesson={lesson.id}'


async def test_codex_client_keeps_approval_rules_and_does_not_inherit_integration_secrets(monkeypatch, tmp_path):
    monkeypatch.setattr(subscription_client, "CODEX_HOME", tmp_path)
    (tmp_path / "config.toml").write_text("", encoding="utf-8")
    monkeypatch.setenv("ZOOM_CLIENT_SECRET", "fixture-zoom-secret")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fixture-telegram-token")
    recorded = {}

    async def start(*command, **kwargs):
        recorded["command"] = command
        recorded["environment"] = kwargs["env"]
        output = Path(command[command.index("--output-last-message") + 1])

        class Process:
            returncode = 0

            async def communicate(self, request):
                recorded["request"] = request
                output.write_text('{"summary":"Тестовый урок"}', encoding="utf-8")
                return b"", b""

        return Process()

    monkeypatch.setattr(subscription_client.asyncio, "create_subprocess_exec", start)
    result = await subscription_client.CodexJsonClient().complete_json("Synthetic transcript")
    assert json.loads(result)["summary"] == "Тестовый урок"
    assert recorded["command"][:2] == ("/usr/local/bin/codex", "exec")
    assert "read-only" in recorded["command"]
    assert 'approval_policy="on-request"' in recorded["command"]
    assert "--ignore-rules" not in recorded["command"]
    assert "--ignore-user-config" not in recorded["command"]
    assert "ZOOM_CLIENT_SECRET" not in recorded["environment"]
    assert "TELEGRAM_BOT_TOKEN" not in recorded["environment"]
    assert recorded["request"].endswith(b"Synthetic transcript")


async def test_codex_client_rejects_external_tools_in_the_dedicated_profile(monkeypatch, tmp_path):
    monkeypatch.setattr(subscription_client, "CODEX_HOME", tmp_path)
    (tmp_path / "config.toml").write_text('[mcp_servers.fixture]\nurl = "https://example.test/mcp"\n', encoding="utf-8")
    with pytest.raises(RuntimeError, match="внешние инструменты"):
        await subscription_client.CodexJsonClient().complete_json("Synthetic transcript")


async def test_late_zoom_transcript_waits_without_spending_model_usage():
    session, lesson, settings = fixtures()

    class Pending:
        async def download(self, lesson):
            raise TranscriptPending()

    llm = LLM()
    processor = Processor(session, settings, source=Pending(), llm=llm, notifier=Notifier())
    await tick(session, settings, processor)
    assert lesson.processing_status == 'waiting_transcript'
    assert llm.calls == 0
    assert not await tick(session, settings, processor)


async def test_notification_retry_reuses_saved_analysis_without_spending_model_usage_again():
    session, lesson, settings = fixtures()

    class BrokenNotifier:
        async def send_message(self, chat_id, text, *, parse_mode=None):
            raise httpx.ConnectError('Sensitive details must not appear in persisted errors')

    llm = LLM()
    processor = Processor(session, settings, source=Source(), llm=llm, notifier=BrokenNotifier())
    await tick(session, settings, processor)
    assert lesson.processing_status == 'retrying'
    assert 'Sensitive' not in lesson.processing_error
    assert lesson.analysis is not None
    lesson.updated_at = now() - timedelta(minutes=3)
    session.commit()
    processor.notifier = Notifier()
    await tick(session, settings, processor)
    assert lesson.processing_status == 'completed'
    assert llm.calls == 1


async def test_expired_zoom_access_is_refreshed_for_the_correct_teacher_and_uuid():
    session, lesson, settings = fixtures()
    requests = []

    def respond(request):
        requests.append(request)
        if request.url.path == '/oauth/token':
            assert b'own-access-refresh' in request.content
            assert b'other-access' not in request.content
            return httpx.Response(200, json={'access_token': 'renewed', 'refresh_token': 'renewed-refresh',
                                             'expires_in': 3600})
        assert request.headers['authorization'] == 'Bearer renewed'
        if request.url.host == 'api.zoom.us':
            assert b'%252Fabc%252F%252F123%253D%253D' in request.url.raw_path
            return httpx.Response(200, json={'uuid': lesson.meeting_uuid, 'recording_files': [
                {'file_type': 'CHAT_MESSAGE', 'download_url': 'https://evil.example/chat'},
                {'file_type': 'TRANSCRIPT', 'status': 'completed',
                 'download_url': 'https://us02web.zoom.us/rec/download/transcript'},
            ]})
        return httpx.Response(200, text='WEBVTT\nStudent: I went yesterday.')

    result = await ZoomSource(session, settings, transport=httpx.MockTransport(respond)).download(lesson)
    assert result.startswith('WEBVTT')
    assert len(requests) == 3
    tokens = session.query(ZoomToken).order_by(ZoomToken.id).all()
    assert tokens[0].access_token == 'renewed'
    assert tokens[1].access_token == 'other-access'


def test_long_reports_preserve_content_and_fit_telegram_message_limits():
    text = 'Sentence ' * 2000
    chunks = list(split_message(text))
    assert ''.join(chunks) == text
    assert all(0 < len(chunk) <= 3500 for chunk in chunks)


async def test_failed_jobs_stop_after_five_attempts_and_stale_jobs_are_recovered():
    session, lesson, settings = fixtures()

    class BrokenSource:
        async def download(self, lesson):
            raise RuntimeError('Zoom temporarily unavailable')

    processor = Processor(session, settings, source=BrokenSource(), llm=LLM(), notifier=Notifier())
    lesson.processing_status = 'subscription_processing'
    lesson.updated_at = now() - timedelta(minutes=21)
    session.commit()
    for number in range(1, 6):
        assert await tick(session, settings, processor)
        assert f'Попытка {number}/5:' in lesson.processing_error
        lesson.updated_at = now() - timedelta(minutes=3)
        session.commit()
    assert lesson.processing_status == 'failed'
    assert not await tick(session, settings, processor)
