import logging
from collections.abc import Awaitable, Callable
from functools import partial

from telegram import (
    Bot,
    BotCommand,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    MenuButtonWebApp,
    ReplyKeyboardMarkup,
    Update,
    WebAppInfo,
)
from telegram.error import TelegramError
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

from app.core.config import Settings, get_settings
from app.db.session import SessionLocal
from app.telegram.commands import TelegramCommandService
from app.telegram.keyboards import ADD_MEETING_BUTTON, CABINET_BUTTON, HELP_BUTTON, REPORT_BUTTON, ZOOM_BUTTON
from app.telegram.notifier import is_silent_telegram_chat
from app.telegram.webapp_links import CABINET_ENTRY_URL

logger = logging.getLogger(__name__)

MENU_METHODS = {
    CABINET_BUTTON: "handle_cards",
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
BOT_COMMANDS = (BotCommand("start", "Открыть главное меню"), BotCommand("help", "Как пользоваться"))


async def register_bot_commands(application: Application) -> None:
    await application.bot.set_my_commands(BOT_COMMANDS)
    await _register_cabinet_menu(application.bot)


async def _register_cabinet_menu(bot: Bot, chat_id: int | None = None) -> None:
    try:
        await bot.set_chat_menu_button(
            chat_id=chat_id,
            menu_button=MenuButtonWebApp(text="Кабинет", web_app=WebAppInfo(url=CABINET_ENTRY_URL)),
        )
    except TelegramError as exc:
        logger.warning("Cannot register the Telegram cabinet menu: %s", type(exc).__name__)


class BotGateway:
    def __init__(self, context: ContextTypes.DEFAULT_TYPE, settings: Settings) -> None:
        self.context = context
        self.settings = settings

    async def send_message(
        self,
        chat_id: int,
        text: str,
        reply_markup: InlineKeyboardMarkup | ReplyKeyboardMarkup | None = None,
        *,
        parse_mode: str | None = None,
    ) -> None:
        if is_silent_telegram_chat(self.settings, chat_id):
            logger.info("Suppressing Telegram bot response for silent user_id=%s", chat_id)
            return
        options = {"parse_mode": parse_mode} if parse_mode is not None else {}
        await self.context.bot.send_message(chat_id=chat_id, text=text, reply_markup=reply_markup, **options)

    async def send_webapp_button(
        self, chat_id: int, text: str, button_text: str, webapp_url: str, *, parse_mode: str | None = None,
    ) -> None:
        if is_silent_telegram_chat(self.settings, chat_id):
            logger.info("Suppressing Telegram bot WebApp button for silent user_id=%s", chat_id)
            return
        reply_markup = InlineKeyboardMarkup.from_button(
            InlineKeyboardButton(text=button_text, web_app=WebAppInfo(url=webapp_url))
        )
        await self.send_message(chat_id, text, reply_markup=reply_markup, parse_mode=parse_mode)

    async def send_inline_buttons(self, chat_id: int, text: str, buttons: list[tuple[str, str]]) -> None:
        if is_silent_telegram_chat(self.settings, chat_id):
            logger.info("Suppressing Telegram bot inline buttons for silent user_id=%s", chat_id)
            return
        reply_markup = InlineKeyboardMarkup(
            [[InlineKeyboardButton(text=label, callback_data=callback_data) for label, callback_data in buttons]]
        )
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
    private_chat = filters.ChatType.PRIVATE
    private_command = partial(CommandHandler, filters=private_chat)
    application.add_handler(private_command("start", _start_handler(settings)))
    application.add_handler(private_command("help", _command_handler("handle_help", settings)))
    application.add_handler(private_command("cancel", _command_handler("handle_menu", settings)))
    application.add_handler(
        private_command("connect", _text_command_handler("handle_connect_alias", settings, "command_args"))
    )
    application.add_handler(private_command("connect_zoom", _command_handler("handle_connect_zoom", settings)))
    application.add_handler(private_command("cards", _command_handler("handle_cards", settings)))
    application.add_handler(
        private_command(
            "demo_lesson", _command_handler("handle_demo_lesson", settings),
        )
    )
    application.add_handler(
        private_command("add_student", _text_command_handler("handle_add_student", settings, "student_name"))
    )
    application.add_handler(private_command("add_group", _add_group_handler(settings)))
    application.add_handler(CallbackQueryHandler(_group_creation_callback_handler(settings), pattern="^group_create_"))
    application.add_handler(
        private_command(
            "add_zoom_meeting", _text_command_handler("handle_add_zoom_meeting", settings),
        )
    )
    application.add_handler(private_command("disconnect_zoom", _command_handler("handle_disconnect_zoom", settings)))
    application.add_handler(private_command("status", _command_handler("handle_status", settings)))
    application.add_handler(private_command("last_report", _command_handler("handle_last_report", settings)))
    application.add_handler(private_command("last_error", _command_handler("handle_last_error", settings)))
    application.add_handler(CallbackQueryHandler(_callback_handler(settings), pattern=r"^ui:"))
    application.add_handler(MessageHandler(private_chat & filters.TEXT & ~filters.COMMAND,
                                           _menu_handler(settings)))
    application.add_handler(private_command("dev_seed_data", _command_handler("handle_dev_seed_data", settings)))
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
    context.user_data.pop("group_creation", None)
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
        elif context.user_data.get("group_creation"):
            await _group_creation_text_handler(settings)(update, context)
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


def _start_handler(settings: Settings) -> Callable[[Update, ContextTypes.DEFAULT_TYPE], Awaitable[None]]:
    async def handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if update.effective_user is None or update.effective_chat is None:
            return

        context.user_data.pop("awaiting_meeting", None)
        context.user_data.pop("group_creation", None)
        with SessionLocal() as session:
            service = TelegramCommandService(
                session=session,
                gateway=BotGateway(context, settings),
                settings=settings,
            )
            has_cabinet = await service.handle_start(
                telegram_user_id=update.effective_user.id,
                chat_id=update.effective_chat.id,
                start_payload=" ".join(context.args or []),
                display_name=getattr(update.effective_user, "full_name", ""),
            )
        if has_cabinet and update.effective_chat.type == "private":
            await _register_cabinet_menu(context.bot, update.effective_chat.id)

    return handler


def _add_group_handler(settings: Settings) -> Callable[[Update, ContextTypes.DEFAULT_TYPE], Awaitable[None]]:
    async def handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if update.effective_user is None or update.effective_chat is None:
            return
        group_spec = " ".join(context.args or [])
        with SessionLocal() as session:
            service = TelegramCommandService(session=session, gateway=BotGateway(context, settings), settings=settings)
            await service.handle_add_group(
                telegram_user_id=update.effective_user.id,
                chat_id=update.effective_chat.id,
                group_spec=group_spec,
            )
        if ":" not in group_spec:
            context.user_data["group_creation"] = {"step": "name"}

    return handler


def _group_creation_text_handler(settings: Settings) -> Callable[[Update, ContextTypes.DEFAULT_TYPE], Awaitable[None]]:
    async def handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        state = context.user_data.get("group_creation")
        if not state or update.effective_user is None or update.effective_chat is None or update.message is None:
            return
        text = update.message.text or ""
        with SessionLocal() as session:
            service = TelegramCommandService(session=session, gateway=BotGateway(context, settings), settings=settings)
            if state.get("step") == "name":
                group_name = text.strip()
                if not group_name:
                    await service.prompt_group_name(update.effective_chat.id)
                    return
                state["group_name"] = group_name
                state["step"] = "members"
                await service.prompt_group_members(chat_id=update.effective_chat.id, group_name=group_name)
                return
            if state.get("step") == "members":
                member_names = await service.handle_group_members_preview(
                    chat_id=update.effective_chat.id,
                    group_name=str(state.get("group_name", "")),
                    raw_member_names=text,
                )
                if member_names is not None:
                    state["member_names"] = member_names
                    state["step"] = "confirm"

    return handler


def _group_creation_callback_handler(
    settings: Settings,
) -> Callable[[Update, ContextTypes.DEFAULT_TYPE], Awaitable[None]]:
    async def handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        if query is None or update.effective_user is None or query.message is None:
            return
        await query.answer()
        if update.effective_chat is None or update.effective_chat.type != "private":
            return
        chat_id = query.message.chat_id
        state = context.user_data.get("group_creation") or {}
        with SessionLocal() as session:
            service = TelegramCommandService(session=session, gateway=BotGateway(context, settings), settings=settings)
            if query.data == "group_create_change":
                context.user_data["group_creation"] = {"step": "name"}
                await service.prompt_group_name(chat_id)
                return
            if query.data == "group_create_confirm":
                group_name = str(state.get("group_name", "")).strip()
                member_names = state.get("member_names")
                if not group_name or not isinstance(member_names, list):
                    context.user_data["group_creation"] = {"step": "name"}
                    await service.prompt_group_name(chat_id)
                    return
                await service.confirm_group_creation(
                    telegram_user_id=update.effective_user.id,
                    chat_id=chat_id,
                    group_name=group_name,
                    member_names=[str(name) for name in member_names],
                )
                context.user_data.pop("group_creation", None)

    return handler


def _command_handler(
    method_name: str, settings: Settings
) -> Callable[[Update, ContextTypes.DEFAULT_TYPE], Awaitable[None]]:
    async def handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await _open_action(update, context, settings, method_name)

    return handler


def _text_command_handler(
    method_name: str, settings: Settings, text_parameter_name: str = "meeting_link"
) -> Callable[[Update, ContextTypes.DEFAULT_TYPE], Awaitable[None]]:
    async def handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        meeting_link = " ".join(context.args or [])
        if not meeting_link and text_parameter_name == "meeting_link":
            await _open_action(update, context, settings, "handle_prompt_meeting")
            return
        context.user_data.pop("awaiting_meeting", None)
        saved = await _invoke(update, context, settings, method_name, **{text_parameter_name: meeting_link})
        if text_parameter_name == "meeting_link" and saved is False:
            context.user_data["awaiting_meeting"] = True

    return handler


