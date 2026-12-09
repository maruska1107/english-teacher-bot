import json

import httpx
import pytest

from app.core.config import Settings
from app.telegram import notifier
from app.telegram.keyboards import ADD_MEETING_BUTTON, next_step
from app.telegram.lesson_reports import format_telegram_report


@pytest.fixture
def telegram_requests(monkeypatch):
    requests = []

    def handle(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 1}})

    client = httpx.AsyncClient
    transport = httpx.MockTransport(handle)
    monkeypatch.setattr(notifier.httpx, "AsyncClient", lambda **kwargs: client(transport=transport, **kwargs))
    return requests


async def test_zoom_confirmation_sends_inline_button_in_telegram_payload(telegram_requests):
    gateway = notifier.TelegramBotNotifier(Settings(telegram_bot_token="123:test", silent_telegram_user_ids=""))
    await gateway.send_message(1001, "Zoom подключён", reply_markup=next_step(True))

    assert telegram_requests == [{
        "chat_id": 1001,
        "text": "Zoom подключён",
        "reply_markup": {"inline_keyboard": [[{
            "text": ADD_MEETING_BUTTON, "callback_data": "ui:add_meeting",
        }]]},
    }]


async def test_reports_without_keyboard_keep_their_existing_payload(telegram_requests):
    gateway = notifier.TelegramBotNotifier(Settings(telegram_bot_token="123:test", silent_telegram_user_ids=""))
    assert await gateway.send_message(1001, "Отчёт") == 1
    assert telegram_requests == [{"chat_id": 1001, "text": "Отчёт"}]


async def test_lesson_report_html_escapes_transcript_and_keeps_review_button(telegram_requests):
    gateway = notifier.TelegramBotNotifier(Settings(telegram_bot_token="123:test"))
    report = format_telegram_report("Отчёт", "<Speaking> & B1\n\nРазбор ошибок\nI go → I went", None)
    await gateway.send_webapp_button(
        1001, report, "Проверить урок", "https://englishtutorai.ru/teacher/cards?lesson=3", parse_mode="HTML",
    )
    [payload] = telegram_requests
    assert payload["parse_mode"] == "HTML"
    assert "&lt;Speaking&gt; &amp; B1" in payload["text"]
    assert "<b>Разбор ошибок</b>\nI go → <b>I went</b>" in payload["text"]
    assert payload["reply_markup"]["inline_keyboard"][0][0]["text"] == "Проверить урок"


def test_formatted_report_stays_within_one_message_for_long_unicode_text():
    report = format_telegram_report("Отчёт", "Тема\n" + "🙂" * 2500, None)
    visible = report.replace("<b>", "").replace("</b>", "")
    assert len(visible.encode("utf-16-le")) <= 7000
    assert visible.endswith("…")


async def test_edit_message_targets_the_existing_message(telegram_requests):
    gateway = notifier.TelegramBotNotifier(Settings(telegram_bot_token="123:test"))
    markup = next_step(True)
    assert await gateway.edit_message(1001, 25, "Новый текст", markup)
    assert telegram_requests == [{
        "chat_id": 1001, "message_id": 25, "text": "Новый текст", "reply_markup": markup.to_dict(),
    }]


async def test_silent_teacher_does_not_receive_confirmation_or_button(telegram_requests):
    gateway = notifier.TelegramBotNotifier(Settings(telegram_bot_token="123:test", silent_telegram_user_ids="1001"))
    await gateway.send_message(1001, "Zoom подключён", reply_markup=next_step(True))
    assert telegram_requests == []
