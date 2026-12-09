from typing import Protocol

import httpx
from telegram import InlineKeyboardMarkup

from app.core.config import Settings


def is_silent_telegram_chat(settings: Settings, chat_id: int) -> bool:
    return chat_id in settings.silent_user_ids


class TelegramNotifierProtocol(Protocol):
    async def send_message(
        self, chat_id: int, text: str, reply_markup: InlineKeyboardMarkup | None = None,
        *, parse_mode: str | None = None,
    ) -> int | None: ...

    async def edit_message(
        self, chat_id: int, message_id: int, text: str, reply_markup: InlineKeyboardMarkup,
    ) -> bool: ...

    async def send_webapp_button(
        self, chat_id: int, text: str, button_text: str, webapp_url: str, *, parse_mode: str | None = None,
    ) -> None: ...


class TelegramBotNotifier:
    def __init__(self, settings: Settings) -> None:
        if settings.telegram_bot_token is None:
            raise RuntimeError("Telegram bot token is not configured")
        self.settings = settings
        self.token = settings.telegram_bot_token.get_secret_value()

    async def send_message(
        self, chat_id: int, text: str, reply_markup: InlineKeyboardMarkup | None = None,
        *, parse_mode: str | None = None,
    ) -> int | None:
        if is_silent_telegram_chat(self.settings, chat_id):
            return None
        payload = {"chat_id": chat_id, "text": text}
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup.to_dict()
        if parse_mode is not None:
            payload["parse_mode"] = parse_mode
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(
                f"https://api.telegram.org/bot{self.token}/sendMessage",
                json=payload,
            )
            response.raise_for_status()
            return response.json()["result"]["message_id"]

    async def edit_message(
        self, chat_id: int, message_id: int, text: str, reply_markup: InlineKeyboardMarkup,
    ) -> bool:
        if is_silent_telegram_chat(self.settings, chat_id):
            return False
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(
                f"https://api.telegram.org/bot{self.token}/editMessageText",
                json={
                    "chat_id": chat_id, "message_id": message_id, "text": text,
                    "reply_markup": reply_markup.to_dict(),
                },
            )
            if response.status_code == 400:
                description = response.json().get("description", "").lower()
                if "message is not modified" in description:
                    return True
                if "message to edit not found" in description or "message can't be edited" in description:
                    return False
            response.raise_for_status()
            return True

    async def send_webapp_button(
        self, chat_id: int, text: str, button_text: str, webapp_url: str, *, parse_mode: str | None = None,
    ) -> None:
        if is_silent_telegram_chat(self.settings, chat_id):
            return
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(
                f"https://api.telegram.org/bot{self.token}/sendMessage",
                json={
                    "chat_id": chat_id,
                    "text": text,
                    **({"parse_mode": parse_mode} if parse_mode is not None else {}),
                    "reply_markup": {
                        "inline_keyboard": [[{"text": button_text, "web_app": {"url": webapp_url}}]],
                    },
                },
            )
            response.raise_for_status()

