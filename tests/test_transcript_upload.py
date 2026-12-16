from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select
from telegram.ext import CallbackQueryHandler, MessageHandler
from test_teacher_lesson_reviews_api import make_session, make_settings, seed_review_lesson

from app.models import Lesson
from app.telegram import transcript_upload as tr
from app.telegram.application import build_telegram_application


@pytest.mark.parametrize("ext,source", [
    (".txt", "\ufeffAnn: Hello!"),
    (".vtt", "WEBVTT\n\n00:01.000 --> 00:04.000 align:start\n<v Ann>Hello!</v>"),
    (".srt", "1\r\n00:00:01,000 --> 00:00:04,000\r\nAnn: Hello!\r\n"),
])
def test_files(ext, source):
    assert tr.parse_file(source.encode(), ext) == "Ann: Hello!"


@pytest.mark.parametrize("raw,ext", [(b"WEBVTT", ".vtt"), (b"a\x00", ".txt"), (b"hi", ".exe"),
                                     (b"\xff", ".txt"), (b"a"*250001, ".txt"), (b"", ".srt")])
def test_invalid(raw, ext):
    with pytest.raises(ValueError):
        tr.parse_file(raw, ext)


async def test_flow(monkeypatch):
    db = make_session()
    teacher, _, profile, _ = seed_review_lesson(db)
    owner, pid = teacher.id, profile.id
    from sqlalchemy.orm import sessionmaker
    monkeypatch.setattr(tr, "SessionLocal", sessionmaker(bind=db.get_bind()))
    handlers = build_telegram_application(make_settings()).handlers[0]
    receive = next(h.callback for h in handlers if isinstance(h, MessageHandler) and h.callback.__name__ == "receive")
    choose = next(h.callback for h in handlers if isinstance(h, CallbackQueryHandler) and h.callback.__name__ == "choose")
    bot = NS(get_file=AsyncMock(return_value=NS(download_as_bytearray=AsyncMock(return_value=b"Ann: Hello!"))))
    ctx = NS(user_data={}, bot=bot)
    msg = NS(chat_id=1001, reply_text=AsyncMock(), caption="14.12.2026 18:30",
             document=NS(file_name="Test.TXT", file_id="abc", file_size=11))
    q = NS(answer=AsyncMock(), edit_message_text=AsyncMock())
    u = NS(effective_message=msg, effective_user=NS(id=1001), effective_chat=NS(id=1001, type="private"), callback_query=q)
    await receive(u, ctx)
    async def press(action):
        q.data = f"tr:{nonce}:{action}"
        await choose(u, ctx)
    nonce = ctx.user_data["import"]["nonce"]
    await press("pick99999")
    assert not bot.get_file.called
    await receive(u, ctx)
    nonce = ctx.user_data["import"]["nonce"]
    await press("cancel")
    assert not bot.get_file.called
    for _ in range(2):
        await receive(u, ctx)
        nonce = ctx.user_data["import"]["nonce"]
        await press(f"pick{pid}")
        await press("go")
        await press("go")
    rows = db.scalars(select(Lesson).where(Lesson.meeting_uuid.like("manual:%"))).all()
    assert len(rows) == 1
    row = rows[0]
    assert (row.teacher_user_id, row.learning_profile_id, row.transcript) == (owner, pid, "Ann: Hello!")
    assert row.processing_status == "pending" and row.started_at.hour == 15
    assert bot.get_file.await_count == 2
    u.effective_chat.id = u.effective_user.id = msg.chat_id = 3003
    await receive(u, ctx)
    assert "import" not in ctx.user_data
    assert tr.queue(db, owner, 0, "Other lesson", None).startswith("Расшифровка принята")
    assert db.scalar(select(Lesson).where(Lesson.transcript == "Other lesson")).learning_profile_id is None


async def test_worker_does_not_call_zoom():
    from test_subscription_worker import LLM, Notifier
    from subscription_worker import Processor, tick

    db = make_session()
    teacher, _, profile, _ = seed_review_lesson(db)
    tr.queue(db, teacher.id, profile.id, "Teacher: What did you do? Student: I go yesterday.", None)
    source = NS(download=AsyncMock(side_effect=AssertionError))
    bot = Notifier()
    settings = make_settings()
    processor = Processor(db, settings, source=source, llm=LLM(), notifier=bot)
    assert await tick(db, settings, processor)
    source.download.assert_not_awaited()
    row = db.scalar(select(Lesson).where(Lesson.meeting_uuid.like("manual:%")))
    assert row.processing_status == "completed" and row.transcript is None
    assert len(bot.messages) == 1 and bot.messages[0][0] == 1001
    assert bot.messages[0][2] == "Проверить урок"

