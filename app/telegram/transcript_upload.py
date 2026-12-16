"""Manual teacher imports. No file content is stored before confirmation."""
import hashlib
import html
import re
import secrets
from datetime import UTC, datetime, timedelta, timezone
from pathlib import PurePath
from time import monotonic

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import TelegramError
from telegram.ext import CallbackQueryHandler, CommandHandler, MessageHandler, filters

from app.db.session import SessionLocal
from app.models import LearningProfile, Lesson
from app.repositories.users import UserRepository
from app.telegram.notifier import is_silent_telegram_chat

LIMIT = 1024 * 1024
PAGE = 6
MSK = timezone(timedelta(hours=3))
HELP = ("Прикрепите расшифровку урока файлом TXT, VTT или SRT в кодировке UTF-8 "
        "(до 1 МБ и 250 000 символов). Сохраните имена говорящих. "
        "В подписи можно указать начало урока в формате ДД.ММ.ГГГГ ЧЧ:ММ по Москве. "
        "Без подписи в истории будет время загрузки.")
DENIED = "Загружать расшифровки можно из аккаунта преподавателя. Для начала отправьте /start."
TIMING = re.compile(r"^(?:\d+:)?\d{2}:\d{2}[.,]\d{3}\s+-->\s+(?:\d+:)?\d{2}:\d{2}[.,]\d{3}.*$")


def parse_file(raw, suffix):
    if suffix not in {".txt", ".srt", ".vtt"} or len(raw) > LIMIT:
        raise ValueError(HELP)
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeError:
        raise ValueError("Сохраните текст в кодировке UTF-8 и пришлите файл ещё раз.") from None
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", text):
        raise ValueError(HELP)
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if suffix != ".txt":
        cues = []
        active = False
        for line in text.splitlines():
            line = line.strip()
            if TIMING.fullmatch(line):
                active = True
            elif not line:
                active = False
            elif active:
                line = re.sub(r"<v(?:\.[^ >]+)? ([^>]+)>", r"\1: ", line)
                cues.append(html.unescape(re.sub(r"<[^<>]{1,160}>", "", line)).strip())
        text = "\n".join(cues).strip()
    if len(text) > 250_000:
        raise ValueError("Слишком длинная расшифровка. Пришлите до 250 000 символов.")
    if not any(c.isalpha() for c in text) or "\x00" in text:
        raise ValueError("Не нашёл реплик. Проверьте файл и пришлите его ещё раз.")
    return text


def teacher_id(db, uid, settings):
    users = UserRepository(db)
    user = users.get_by_telegram_id(uid)
    if user and user.is_active and user.role == "teacher" and users.has_teacher_access(uid, user, settings):
        return user.id
    return None


def target(db, owner, pid):
    if not pid:
        return "Только отчёт для меня"
    name = db.scalar(select(LearningProfile.name).where(
        LearningProfile.teacher_user_id == owner, LearningProfile.id == pid))
    if not name:
        raise ValueError("Профиль недоступен. Отправьте файл ещё раз.")
    return name


def queue(db, owner, pid, text, started):
    target(db, owner, pid)
    key = f"manual:{owner}:" + hashlib.sha256(text.encode()).hexdigest()
    if db.scalar(select(Lesson.id).where(Lesson.meeting_uuid == key)):
        return "Этот файл уже добавлен. Проверьте раздел «Уроки»."
    db.add(Lesson(teacher_user_id=owner, learning_profile_id=pid or None,
                  meeting_id="Файл", meeting_uuid=key, started_at=started.astimezone(UTC) if started else None,
                  transcript=text, processing_status="pending"))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if db.scalar(select(Lesson.id).where(Lesson.meeting_uuid == key)):
            return "Этот файл уже добавлен. Проверьте раздел «Уроки»."
        raise
    return "Расшифровка принята. Когда анализ завершится, я пришлю вам отчёт."


def picker(db, owner, nonce, page=0):
    rows = db.execute(select(LearningProfile.id, LearningProfile.name, LearningProfile.profile_type)
                      .where(LearningProfile.teacher_user_id == owner)
                      .order_by(LearningProfile.name, LearningProfile.id)
                      .offset(page * PAGE).limit(PAGE + 1)).all()

    def button(label, action):
        return InlineKeyboardButton(label, callback_data=f"tr:{nonce}:{action}")

    buttons = [[button(("Группа · " if kind == "group" else "Ученик · ") + name[:46], f"pick{i}")]
               for i, name, kind in rows[:PAGE]]
    nav = []
    if page:
        nav.append(button("← Назад", f"page{page-1}"))
    if len(rows) > PAGE:
        nav.append(button("Далее →", f"page{page+1}"))
    if nav:
        buttons.append(nav)
    buttons.extend([[button("Только отчёт для меня", "pick0")], [button("Отмена", "cancel")]])
    return InlineKeyboardMarkup(buttons)


PROMPT = ("Выберите ученика или группу, чтобы подготовить карточки и задание. "
          "Если нужен только личный отчёт, можно продолжить без группы. "
          "Ученикам ничего не отправится автоматически.")


def register_imports(application, settings):
    def identify(update):
        chat, user = update.effective_chat, update.effective_user
        if not chat or chat.type != "private" or not user or user.id != chat.id:
            return None
        if is_silent_telegram_chat(settings, chat.id):
            return None
        with SessionLocal() as db:
            return teacher_id(db, chat.id, settings)

    async def receive(update, context):
        msg = update.effective_message
        owner = identify(update)
        if not owner:
            if not is_silent_telegram_chat(settings, msg.chat_id):
                await msg.reply_text(DENIED)
            return
        doc = msg.document
        ext = PurePath(doc.file_name or "").suffix.lower() if doc else ""
        if ext not in (".txt", ".srt", ".vtt") or not doc.file_size or doc.file_size > LIMIT:
            await msg.reply_text(HELP)
            return
        try:
            date = datetime.strptime(msg.caption.strip(), "%d.%m.%Y %H:%M").replace(tzinfo=MSK) if msg.caption else None
        except ValueError:
            await msg.reply_text("Пришлите файл без подписи или укажите время по Москве, например 14.12.2026 18:30.")
            return
        nonce = secrets.token_hex(6)
        with SessionLocal() as db:
            markup = picker(db, owner, nonce)
        context.user_data.pop("group_creation", None)
        context.user_data["import"] = dict(owner=owner, nonce=nonce, until=monotonic()+1800,
                                           file=doc.file_id, ext=ext, date=date)
        await msg.reply_text(PROMPT, reply_markup=markup)

    async def choose(update, context):
        query = update.callback_query
        owner = identify(update)
        _, nonce, action = query.data.split(":")
        state = context.user_data.get("import", {})
        if (not owner or state.get("owner") != owner or nonce != state.get("nonce")
                or state["until"] < monotonic()):
            await query.answer("Эта загрузка закрыта. При необходимости отправьте файл ещё раз.", show_alert=True)
            return
        await query.answer()
        try:
            if action.startswith("page"):
                with SessionLocal() as db:
                    markup = picker(db, owner, nonce, int(action[4:]))
                state.pop("pid", None)
                await query.edit_message_text(PROMPT, reply_markup=markup)
                return
            if action.startswith("pick"):
                pid = int(action[4:])
                with SessionLocal() as db:
                    name = target(db, owner, pid)
                state["pid"] = pid
                when = state["date"].strftime("%d.%m.%Y %H:%M МСК") if state["date"] else "по времени загрузки"
                await query.edit_message_text(
                    f"{name}\nДата урока — {when}\n\nТекст будет передан ИИ для анализа. "
                    "Продолжайте, если участники согласны на обработку.",
                    reply_markup=InlineKeyboardMarkup([
                        [InlineKeyboardButton("Начать анализ", callback_data=f"tr:{nonce}:go")],
                        [InlineKeyboardButton("Назад", callback_data=f"tr:{nonce}:page0"),
                         InlineKeyboardButton("Отмена", callback_data=f"tr:{nonce}:cancel")]]))
                return
            if action == "cancel":
                result = "Загрузка отменена."
            elif action == "go" and "pid" in state:
                try:
                    remote = await context.bot.get_file(state["file"])
                    raw = await remote.download_as_bytearray()
                except TelegramError:
                    await query.edit_message_text("Не удалось получить файл из Telegram. Пришлите его ещё раз.")
                    context.user_data.pop("import", None)
                    return
                text = parse_file(raw, state["ext"])
                with SessionLocal() as db:
                    if teacher_id(db, update.effective_user.id, settings) != owner:
                        raise ValueError(DENIED)
                    result = queue(db, owner, state["pid"], text, state["date"])
            else:
                return
        except ValueError as exc:
            result = str(exc)
        except SQLAlchemyError:
            result = "Не удалось сохранить урок. Проверьте раздел «Уроки» и повторите загрузку."
        context.user_data.pop("import", None)
        await query.edit_message_text(result)

    private = filters.ChatType.PRIVATE
    application.add_handler(CommandHandler("upload", receive, filters=private))
    application.add_handler(MessageHandler(private & filters.Document.ALL, receive))
    pattern = r"^tr:[a-f0-9]{12}:(?:page\d{1,6}|pick\d{1,18}|cancel|go)$"
    application.add_handler(CallbackQueryHandler(choose, pattern=pattern))

