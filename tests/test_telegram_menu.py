from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.db.base import Base
from app.models import User, ZoomMeetingSubscription, ZoomToken
from app.telegram import application
from app.telegram.commands import TelegramCommandService
from app.telegram.keyboards import ADD_MEETING_BUTTON, CABINET_BUTTON, HELP_BUTTON, REPORT_BUTTON, ZOOM_BUTTON
from app.telegram.messages import HELP_TEXT, START_MEETING_TEXT


@pytest.fixture
def menu_env(monkeypatch):
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False)
    monkeypatch.setattr(application, "SessionLocal", factory)
    settings = Settings(
        app_env="test", allowed_telegram_teacher_ids="1001,1002",
        telegram_admin_id=9001, silent_telegram_user_ids="",
    )
    bot = SimpleNamespace(send_message=AsyncMock(), set_chat_menu_button=AsyncMock())
    context = SimpleNamespace(bot=bot, user_data={}, args=[])
    yield factory, settings, context
    engine.dispose()


def update(text="", user_id=1001, callback=None):
    return SimpleNamespace(
        effective_user=SimpleNamespace(id=user_id),
        effective_chat=SimpleNamespace(id=user_id, type="private"),
        effective_message=SimpleNamespace(text=text),
        callback_query=(SimpleNamespace(data=callback, answer=AsyncMock()) if callback else None),
    )


def seed_zoom(factory, user_id=1001):
    with factory() as session:
        teacher = User(telegram_user_id=user_id, role="teacher", is_active=True)
        session.add(teacher)
        session.flush()
        session.add(ZoomToken(
            user_id=teacher.id, zoom_account_id="test-account", zoom_user_id="test-user",
            access_token="test-access", refresh_token="test-refresh",
            expires_at=datetime(2030, 1, 1, tzinfo=UTC),
        ))
        session.commit()


async def test_start_displays_cabinet_and_menu_for_connected_teacher(menu_env):
    factory, settings, context = menu_env
    seed_zoom(factory)
    await application._command_handler("handle_start", settings)(update(), context)

    greeting, next_action = context.bot.send_message.call_args_list
    keyboard = greeting.kwargs["reply_markup"]
    assert [[button.text for button in row] for row in keyboard.keyboard] == [
        [REPORT_BUTTON, ADD_MEETING_BUTTON], [ZOOM_BUTTON, HELP_BUTTON],
    ]
    assert keyboard.resize_keyboard and keyboard.is_persistent
    assert next_action.kwargs["reply_markup"].inline_keyboard[1][0].web_app.url == "https://englishtutorai.ru/teacher/cards"
    assert next_action.kwargs["text"] == START_MEETING_TEXT
    assert next_action.kwargs["reply_markup"].inline_keyboard[0][0].callback_data == "ui:add_meeting"


async def test_start_registers_persistent_cabinet_for_the_private_teacher_chat(menu_env):
    _, settings, context = menu_env
    handler = application._start_handler(settings)

    await handler(update(user_id=7777), context)
    context.bot.set_chat_menu_button.assert_not_awaited()

    await handler(update(user_id=1001), context)
    params = context.bot.set_chat_menu_button.await_args.kwargs
    assert params["chat_id"] == 1001
    assert params["menu_button"].text == "Кабинет"
    assert params["menu_button"].web_app.url == "https://englishtutorai.ru/cabinet"


async def test_meeting_button_retries_invalid_link_then_saves_only_for_sender(menu_env):
    factory, settings, context = menu_env
    handler = application._menu_handler(settings)
    await handler(update(ADD_MEETING_BUTTON), context)
    assert context.user_data["awaiting_meeting"] is True
    await handler(update("ошибка"), context)
    assert context.user_data["awaiting_meeting"] is True
    with factory() as session:
        assert session.query(ZoomMeetingSubscription).count() == 0

    await handler(update("https://us06web.zoom.us/j/987654321?pwd=test"), context)
    assert "awaiting_meeting" not in context.user_data
    with factory() as session:
        subscription = session.query(ZoomMeetingSubscription).one()
        teacher = session.get(User, subscription.user_id)
        assert teacher.telegram_user_id == 1001
        assert subscription.meeting_id == "987654321"


@pytest.mark.parametrize("label", [CABINET_BUTTON, HELP_BUTTON, REPORT_BUTTON, ZOOM_BUTTON])
async def test_menu_actions_cancel_pending_meeting_input(menu_env, label):
    factory, settings, context = menu_env
    handler = application._menu_handler(settings)
    await handler(update(ADD_MEETING_BUTTON), context)
    await handler(update(label), context)
    assert "awaiting_meeting" not in context.user_data
    await handler(update("https://zoom.us/j/123456789"), context)
    with factory() as session:
        assert session.query(ZoomMeetingSubscription).count() == 0


async def test_help_contains_setup_requirements_and_data_notice(menu_env):
    _, settings, context = menu_env
    await application._menu_handler(settings)(update(HELP_BUTTON), context)
    assert context.bot.send_message.call_args.kwargs["text"] == HELP_TEXT
    assert "облачной записи" in HELP_TEXT
    assert "уведомить учеников" in HELP_TEXT
    assert "не хранит видео-записи" in HELP_TEXT


async def test_callbacks_require_access_and_never_arm_input_for_unknown_user(menu_env):
    factory, settings, context = menu_env
    handler = application._callback_handler(settings)
    for callback in application.CALLBACK_METHODS:
        event = update(user_id=7777, callback=callback)
        await handler(event, context)
        event.callback_query.answer.assert_awaited_once()
        assert "нет доступа" in context.bot.send_message.call_args.kwargs["text"]
    assert "awaiting_meeting" not in context.user_data
    with factory() as session:
        assert session.query(User).count() == 0


async def test_disconnect_button_requires_confirmation_and_preserves_other_teacher(menu_env):
    factory, settings, context = menu_env
    seed_zoom(factory)
    seed_zoom(factory, 1002)
    handler = application._callback_handler(settings)
    await handler(update(callback="ui:ask_disconnect"), context)
    with factory() as session:
        assert session.query(ZoomToken).count() == 2
    markup = context.bot.send_message.call_args.kwargs["reply_markup"]
    assert markup.inline_keyboard[0][0].callback_data == "ui:disconnect_zoom"

    await handler(update(callback="ui:my_zoom"), context)
    with factory() as session:
        assert session.query(ZoomToken).count() == 2
    await handler(update(callback="ui:disconnect_zoom"), context)
    with factory() as session:
        remaining = session.query(ZoomToken).one()
        assert session.get(User, remaining.user_id).telegram_user_id == 1002


async def test_add_meeting_callback_and_commands_control_pending_state(menu_env):
    _, settings, context = menu_env
    await application._callback_handler(settings)(update(callback="ui:add_meeting"), context)
    assert context.user_data["awaiting_meeting"] is True
    await application._command_handler("handle_start", settings)(update(), context)
    assert "awaiting_meeting" not in context.user_data
    await application._text_command_handler("handle_add_zoom_meeting", settings)(update(), context)
    assert context.user_data["awaiting_meeting"] is True
    await application._command_handler("handle_menu", settings)(update(), context)
    assert "awaiting_meeting" not in context.user_data


async def test_each_reply_button_rejects_unknown_teacher(menu_env):
    factory, settings, context = menu_env
    handler = application._menu_handler(settings)
    for label in application.MENU_METHODS:
        await handler(update(label, user_id=7777), context)
        assert "нет доступа" in context.bot.send_message.call_args.kwargs["text"]
    assert "awaiting_meeting" not in context.user_data
    with factory() as session:
        assert session.query(User).count() == 0


async def test_bot_gateway_forwards_keyboard_and_respects_silent_chats(menu_env):
    _, settings, context = menu_env
    settings.silent_telegram_user_ids = "1002"
    markup = application.ReplyKeyboardMarkup([["test"]])
    gateway = application.BotGateway(context, settings)
    await gateway.send_message(1001, "visible", reply_markup=markup)
    await gateway.send_message(1002, "silent", reply_markup=markup)
    context.bot.send_message.assert_awaited_once_with(chat_id=1001, text="visible", reply_markup=markup)


def test_application_registers_private_text_and_callback_handlers():
    settings = Settings(telegram_bot_token="123:abc")
    bot_app = application.build_telegram_application(settings)
    handlers = bot_app.handlers[0]
    assert any(isinstance(handler, application.CallbackQueryHandler) for handler in handlers)
    assert any(isinstance(handler, application.MessageHandler) for handler in handlers)


async def test_start_without_access_does_not_send_keyboard(menu_env):
    factory, settings, context = menu_env
    with factory() as session:
        service = TelegramCommandService(session, application.BotGateway(context, settings), settings)
        await service.handle_start(7777, 7777)
    context.bot.send_message.assert_awaited_once()
    assert context.bot.send_message.call_args.kwargs["reply_markup"] is None



async def test_cabinet_reply_button_opens_authenticated_webapp_and_cancels_link_input(menu_env):
    _, settings, context = menu_env
    handler = application._menu_handler(settings)
    await handler(update(ADD_MEETING_BUTTON), context)
    await handler(update(CABINET_BUTTON), context)
    assert "awaiting_meeting" not in context.user_data
    markup = context.bot.send_message.call_args.kwargs["reply_markup"]
    button = markup.inline_keyboard[0][0]
    assert button.text == CABINET_BUTTON
    assert button.web_app.url == "https://englishtutorai.ru/teacher/cards"
