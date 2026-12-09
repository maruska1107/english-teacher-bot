import logging

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload
from starlette.concurrency import run_in_threadpool
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

from app.models import StudentHomework
from app.telegram.messages import STUDENT_LESSON_READY_TEXT
from app.telegram.notifier import TelegramNotifierProtocol
from app.telegram.webapp_links import student_lesson_url

logger = logging.getLogger(__name__)


def homework_delivery_status(homework: StudentHomework) -> str:
    chat_id = homework.student.telegram_user_id
    if chat_id is None:
        return "unlinked"
    if homework.telegram_chat_id not in {None, chat_id} or homework.telegram_delivery_status == "unlinked":
        return "not_sent"
    return homework.telegram_delivery_status or "unknown"


def _notification_content(homework: StudentHomework, lesson_id: int) -> tuple[str, InlineKeyboardMarkup]:
    has_homework = bool(homework.homework_items or homework.edvibe_url)
    has_cards = homework.new_cards_count > 0
    lines = []
    if has_homework:
        lines.append("📝 Домашка добавлена")
    if has_cards:
        lines.append(f"🧠 Новые карточки: {homework.new_cards_count}")
    text = STUDENT_LESSON_READY_TEXT
    if lines:
        text += "\n\n" + "\n".join(lines)

    button_text = {
        (True, True): "Открыть ДЗ и карточки",
        (True, False): "Открыть ДЗ",
        (False, True): "Открыть итоги и карточки",
        (False, False): "Открыть итоги урока",
    }[has_homework, has_cards]
    buttons = [[InlineKeyboardButton(button_text, web_app=WebAppInfo(student_lesson_url(lesson_id)))]]
    if homework.edvibe_url:
        buttons.append([InlineKeyboardButton("Открыть задание в Edvibe", url=homework.edvibe_url)])
    return text, InlineKeyboardMarkup(buttons)


async def deliver_homework_notification(
    session: Session, notifier: TelegramNotifierProtocol, homework_id: int, *, correction: bool = False,
) -> None:
    # Serialize sends and corrections for this student. Commit each result so the
    # rest of the group can be retried independently if the request is interrupted.
    homework = await run_in_threadpool(
        session.scalar,
        select(StudentHomework)
        .options(joinedload(StudentHomework.student))
        .where(StudentHomework.id == homework_id)
        .execution_options(populate_existing=True)
        .with_for_update(of=StudentHomework),
    )
    if homework is None or homework.lesson_id is None:
        session.commit()
        return
    chat_id = homework.student.telegram_user_id
    if chat_id is None:
        homework.telegram_delivery_status = "unlinked"
    elif homework_delivery_status(homework) in {"pending", "not_sent", "failed", "muted"}:
        text, markup = _notification_content(homework, homework.lesson_id)
        if homework.telegram_chat_id != chat_id:
            homework.telegram_chat_id = chat_id
            homework.telegram_message_id = None
        try:
            message_id = homework.telegram_message_id
            if message_id is None or not await notifier.edit_message(chat_id, message_id, text, markup):
                if correction:
                    title = f"🔗 Материалы урока обновлены · {homework.lesson_date_label}"
                    text = text.replace(STUDENT_LESSON_READY_TEXT, title, 1)
                message_id = await notifier.send_message(chat_id, text, reply_markup=markup)
            if message_id is None:
                homework.telegram_delivery_status = "muted"
            else:
                homework.telegram_message_id = message_id
                homework.telegram_delivery_status = "sent"
        except Exception as exc:
            homework.telegram_delivery_status = "failed"
            logger.warning("Homework notification %s failed: %s", homework_id, type(exc).__name__)
    session.commit()
