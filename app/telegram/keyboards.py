from telegram import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, WebAppInfo

from app.telegram.webapp_links import TEACHER_WEBAPP_URL

REPORT_BUTTON = "📋 Последний отчёт"
ADD_MEETING_BUTTON = "➕ Добавить конференцию"
ZOOM_BUTTON = "⚙️ Мой Zoom"
HELP_BUTTON = "❓ Как пользоваться"
CABINET_BUTTON = "Открыть кабинет"
CABINET_URL = TEACHER_WEBAPP_URL


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [[REPORT_BUTTON, ADD_MEETING_BUTTON], [ZOOM_BUTTON, HELP_BUTTON]],
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder="Выберите действие в меню",
    )


def next_step(zoom_connected: bool) -> InlineKeyboardMarkup:
    if zoom_connected:
        button = InlineKeyboardButton(ADD_MEETING_BUTTON, callback_data="ui:add_meeting")
    else:
        button = InlineKeyboardButton("Подключить Zoom", callback_data="ui:connect_zoom")
    return InlineKeyboardMarkup([[button]])


def welcome_actions(zoom_connected: bool) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        *next_step(zoom_connected).inline_keyboard,
        [InlineKeyboardButton(CABINET_BUTTON, web_app=WebAppInfo(url=CABINET_URL))],
    ])


def zoom_menu(zoom_connected: bool) -> InlineKeyboardMarkup:
    if zoom_connected:
        return InlineKeyboardMarkup(
            [
                [InlineKeyboardButton(ADD_MEETING_BUTTON, callback_data="ui:add_meeting")],
                [InlineKeyboardButton("Отключить Zoom", callback_data="ui:ask_disconnect")],
            ]
        )
    return next_step(False)


def disconnect_confirmation() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[
            InlineKeyboardButton("Да, отключить", callback_data="ui:disconnect_zoom"),
            InlineKeyboardButton("Назад", callback_data="ui:my_zoom"),
        ]]
    )
