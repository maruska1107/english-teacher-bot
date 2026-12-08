"""Inspect the Telegram command list; pass --apply to publish the teacher menu.

Run inside the configured backend container, for example by piping this file
to `docker compose exec -T backend python - --apply`. This sends no chat messages.
Telegram stores this menu, so a backend restart is unnecessary.
"""

import asyncio
import json
import sys

from telegram import Bot, BotCommand, BotCommandScopeDefault

from app.core.config import get_settings

COMMANDS = (
    BotCommand("start", "Открыть главное меню"),
    BotCommand("help", "Как пользоваться"),
)


async def main(apply: bool = False) -> None:
    settings = get_settings()
    if settings.telegram_bot_token is None:
        raise RuntimeError("Telegram bot is not configured")
    async with Bot(settings.telegram_bot_token.get_secret_value()) as bot:
        me = await bot.get_me()
        if me.username != "EnglishTutorHelperAIBot":
            raise RuntimeError("Unexpected Telegram bot")
        scope = BotCommandScopeDefault()
        if apply:
            await bot.set_my_commands(COMMANDS, scope=scope)
        actual = await bot.get_my_commands(scope=scope)
        if apply and actual != COMMANDS:
            raise RuntimeError("Telegram command menu verification failed")
        print(json.dumps([command.to_dict() for command in actual], ensure_ascii=False))


if __name__ == "__main__":
    try:
        asyncio.run(main(apply="--apply" in sys.argv[1:]))
    except Exception as exc:
        print("Command menu update failed:", type(exc).__name__)
        raise SystemExit(1) from None

