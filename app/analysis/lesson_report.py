import re
from datetime import UTC, datetime, timedelta, timezone
from textwrap import shorten

from app.schemas.analysis import LessonAnalysisResult
from app.schemas.teacher_lesson_reviews import LessonReviewContent

REPORT_HEADINGS = ("Тема", "Разбор ошибок", "Что получилось", "Домашка")
MOSCOW_TIME = timezone(timedelta(hours=3))


def format_lesson_start(started_at: datetime) -> str:
    start = started_at if started_at.tzinfo is not None else started_at.replace(tzinfo=UTC)
    return f"{start.astimezone(MOSCOW_TIME):%d.%m.%Y в %H:%M} МСК"


def _transcript_words(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.casefold()))


def build_lesson_draft(result: LessonAnalysisResult, transcript: str) -> LessonReviewContent:
    summary = " ".join(result.summary.split())
    topic = " ".join(re.split(r"(?<=[.!?…])\s+", summary, maxsplit=2)[:2])
    strengths = [shorten(item, width=145, placeholder="…") for item in result.strengths if item.strip()][:2]
    homework = [item.strip() for item in result.homework if item.strip()]
    spoken_words = f" {_transcript_words(transcript)} "
    corrections = []
    seen_patterns = set()
    for mistake in result.mistakes:
        quote = " ".join(mistake.quote.split())
        words = _transcript_words(quote)
        correction = " ".join(mistake.correction.split())
        if not words or f" {words} " not in spoken_words or len(quote) > 110 or len(correction) > 110:
            continue
        if not correction or quote == correction:
            continue
        pattern = shorten(mistake.pattern or "", width=52, placeholder="…")
        key = _transcript_words(pattern) or (words, _transcript_words(correction))
        if key in seen_patterns:
            continue
        seen_patterns.add(key)

        lines = [f"• {pattern}" if pattern else "", f"{quote} → {correction}"]
        lines.append(shorten(mistake.explanation, width=175, placeholder="…"))
        practice = shorten(mistake.practice or "", width=110, placeholder="…")
        if practice:
            lines.append(f"Для тренировки — {practice}")
        corrections.append("\n".join(line for line in lines if line))
        if len(corrections) == 4:
            break

    return LessonReviewContent(
        summary_text=shorten(topic, width=240, placeholder="…"),
        wins_text="\n".join(strengths),
        focus_text="\n\n".join(corrections),
        homework_items=homework,
    )


def format_lesson_report(draft: LessonReviewContent) -> str:
    assigned_homework = " · ".join(draft.homework_items)
    homework = (
        shorten(assigned_homework, width=350, placeholder="…") if assigned_homework else "На уроке не прозвучала."
    )
    sections = (draft.summary_text, draft.focus_text, draft.wins_text, homework)
    return "\n\n".join(f"{heading}\n{text}" for heading, text in zip(REPORT_HEADINGS, sections, strict=True) if text)
