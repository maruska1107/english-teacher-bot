import re
from textwrap import shorten

from app.schemas.analysis import LessonAnalysisResult
from app.schemas.teacher_lesson_reviews import LessonReviewContent


def _transcript_words(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.casefold()))


def build_lesson_draft(result: LessonAnalysisResult, transcript: str) -> LessonReviewContent:
    summary = " ".join(result.summary.split())
    topic = re.split(r"(?<=[.!?…])\s+", summary, maxsplit=1)[0]
    strengths = [shorten(item, width=145, placeholder="…") for item in result.strengths if item.strip()][:2]
    homework = [item.strip() for item in result.homework if item.strip()]
    spoken_words = f" {_transcript_words(transcript)} "
    corrections = []
    for mistake in result.mistakes:
        quote = " ".join(mistake.quote.split())
        words = _transcript_words(quote)
        correction = " ".join(mistake.correction.split())
        if not words or f" {words} " not in spoken_words or len(quote) > 110 or len(correction) > 110:
            continue
        if not correction or quote == correction:
            continue
        explanation = shorten(mistake.explanation, width=140, placeholder="…")
        corrections.append(f"{quote} → {correction}\n{explanation}".strip())
        if len(corrections) == 3:
            break

    return LessonReviewContent(
        summary_text=shorten(topic, width=185, placeholder="…"),
        wins_text="\n".join(strengths),
        focus_text="\n\n".join(corrections),
        homework_items=homework,
    )


def format_lesson_report(draft: LessonReviewContent) -> str:
    assigned_homework = " · ".join(draft.homework_items)
    homework = (
        shorten(assigned_homework, width=350, placeholder="…") if assigned_homework else "На уроке не прозвучала."
    )
    sections = (
        ("Тема", draft.summary_text),
        ("Что получилось", draft.wins_text),
        ("Что повторить", draft.focus_text),
        ("Домашка", homework),
    )
    return "\n\n".join(f"{heading}\n{text}" for heading, text in sections if text)
