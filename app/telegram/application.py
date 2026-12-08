import logging
from collections.abc import Awaitable, Callable

from telegram import InlineKeyboardMarkup, ReplyKeyboardMarkup, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

from app.core.config import Settings, get_settings
from app.db.session import SessionLocal
from app.telegram.commands import TelegramCommandService
from app.telegram.keyboards import ADD_MEETING_BUTTON, HELP_BUTTON, REPORT_BUTTON, ZOOM_BUTTON
from app.telegram.notifier import is_silent_telegram_chat

logger = logging.getLogger(__name__)

MENU_METHODS = {
    REPORT_BUTTON: "handle_last_report",
    ADD_MEETING_BUTTON: "handle_prompt_meeting",
    ZOOM_BUTTON: "handle_my_zoom",
    HELP_BUTTON: "handle_help",
}
CALLBACK_METHODS = {
    "ui:connect_zoom": "handle_connect_zoom",
    "ui:add_meeting": "handle_prompt_meeting",
    "ui:my_zoom": "handle_my_zoom",
    "ui:ask_disconnect": "handle_ask_disconnect",
    "ui:disconnect_zoom": "handle_disconnect_zoom",
}


class BotGateway:
    def __init__(self, context: ContextTypes.DEFAULT_TYPE, settings: Settings) -> None:
        self.context = context
        self.settings = settings

    async def send_message(
        self,
        chat_id: int,
        text: str,
        reply_markup: InlineKeyboardMarkup | ReplyKeyboardMarkup | None = None,
    ) -> None:
        if is_silent_telegram_chat(self.settings, chat_id):
            logger.info("Suppressing Telegram bot response for silent user_id=%s", chat_id)
            return
        await self.context.bot.send_message(chat_id=chat_id, text=text, reply_markup=reply_markup)


def is_telegram_bot_configured(settings: Settings) -> bool:
    token = settings.telegram_bot_token.get_secret_value() if settings.telegram_bot_token else ""
    return bool(token and token != "replace-me")


def build_telegram_application(settings: Settings | None = None) -> Application | None:
    settings = settings or get_settings()
    if not is_telegram_bot_configured(settings):
        return None

    token_secret = settings.telegram_bot_token
    if token_secret is None:
        return None
    token = token_secret.get_secret_value()
    application = Application.builder().token(token).build()
    application.add_handler(CommandHandler("start", _command_handler("handle_start", settings)))
    application.add_handler(CommandHandler("help", _command_handler("handle_help", settings)))
    application.add_handler(CommandHandler("cancel", _command_handler("handle_menu", settings)))
    application.add_handler(CommandHandler("connect_zoom", _command_handler("handle_connect_zoom", settings)))
    application.add_handler(
        CommandHandler("add_zoom_meeting", _text_command_handler("handle_add_zoom_meeting", settings))
    )
    application.add_handler(CommandHandler("disconnect_zoom", _command_handler("handle_disconnect_zoom", settings)))
    application.add_handler(CommandHandler("status", _command_handler("handle_status", settings)))
    application.add_handler(CommandHandler("last_report", _command_handler("handle_last_report", settings)))
    application.add_handler(CommandHandler("last_error", _command_handler("handle_last_error", settings)))
    application.add_handler(CallbackQueryHandler(_callback_handler(settings), pattern=r"^ui:"))
    application.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND,
                                           _menu_handler(settings)))
    application.add_error_handler(_error_handler)
    return application


async def _invoke(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    settings: Settings,
    method_name: str,
    **kwargs: str,
) -> object:
    if update.effective_user is None or update.effective_chat is None:
        return None
    with SessionLocal() as session:
        service = TelegramCommandService(session=session, gateway=BotGateway(context, settings), settings=settings)
        return await getattr(service, method_name)(
            telegram_user_id=update.effective_user.id,
            chat_id=update.effective_chat.id,
            **kwargs,
        )


async def _open_action(
    update: Update, context: ContextTypes.DEFAULT_TYPE, settings: Settings, method_name: str
) -> None:
    context.user_data.pop("awaiting_meeting", None)
    accepted = await _invoke(update, context, settings, method_name)
    if method_name == "handle_prompt_meeting" and accepted:
        context.user_data["awaiting_meeting"] = True


def _menu_handler(settings: Settings) -> Callable[[Update, ContextTypes.DEFAULT_TYPE], Awaitable[None]]:
    async def handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if update.effective_message is None:
            return
        text = update.effective_message.text or ""
        method_name = MENU_METHODS.get(text)
        if method_name:
            await _open_action(update, context, settings, method_name)
        elif context.user_data.get("awaiting_meeting"):
            saved = await _invoke(update, context, settings, "handle_add_zoom_meeting", meeting_link=text)
            if saved:
                context.user_data.pop("awaiting_meeting", None)
        else:
            await _open_action(update, context, settings, "handle_menu")

    return handler


def _callback_handler(settings: Settings) -> Callable[[Update, ContextTypes.DEFAULT_TYPE], Awaitable[None]]:
    async def handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        if query is None:
            return
        await query.answer()
        if update.effective_chat is None or update.effective_chat.type != "private":
            return
        method_name = CALLBACK_METHODS.get(query.data)
        if method_name:
            await _open_action(update, context, settings, method_name)

    return handler


async def _error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Telegram update failed", exc_info=context.error)


def _command_handler(
    method_name: str, settings: Settings
) -> Callable[[Update, ContextTypes.DEFAULT_TYPE], Awaitable[None]]:
    async def handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await _open_action(update, context, settings, method_name)

    return handler


def _text_command_handler(
    method_name: str, settings: Settings
) -> Callable[[Update, ContextTypes.DEFAULT_TYPE], Awaitable[None]]:
    async def handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        meeting_link = " ".join(context.args or [])
        if not meeting_link:
            await _open_action(update, context, settings, "handle_prompt_meeting")
            return
        context.user_data.pop("awaiting_meeting", None)
        saved = await _invoke(update, context, settings, method_name, meeting_link=meeting_link)
        if not saved and update.effective_user and update.effective_user.id in settings.allowed_teacher_ids:
            context.user_data["awaiting_meeting"] = True

    return handler

