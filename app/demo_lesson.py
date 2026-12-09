from datetime import UTC, datetime

from app.analysis.lesson_report import format_lesson_report
from app.schemas.teacher_lesson_reviews import LessonReviewContent

DEMO_REVIEW = LessonReviewContent(
    summary_text="Практиковали вопросы в Past Simple в диалоге о поездках.",
    wins_text="Составили вопросы с did и использовали новые выражения в диалоге.",
    focus_text="Where you went? → Where did you go?\nПосле did используем начальную форму глагола.",
    homework_items=["Написать два вопроса с did о прошлой поездке."],
)


def demo_report_text() -> str:
    return f"Демо-отчёт по уроку\nSpeaking B1\n\n{format_lesson_report(DEMO_REVIEW)}"


def demo_lesson_data() -> dict:
    entries = [
        ("look forward to", "с нетерпением ждать", "I'm looking forward to our trip."),
        ("run out of", "исчерпать запас", "We ran out of water."),
        ("boarding pass", "посадочный талон", "Please show your boarding pass."),
    ]
    return {
        **DEMO_REVIEW.model_dump(),
        "lesson_id": 1,
        "profile_name": "Демо · Speaking B1",
        "lesson_at": datetime.now(UTC).isoformat(),
        "status": "review",
        "cards": [
            {"id": card_id, "term": term, "translation_ru": translation, "example_sentence": example}
            for card_id, (term, translation, example) in enumerate(entries, start=1)
        ],
        "recipients": [{"student_id": 1, "name": "Демо-ученик", "telegram_connected": False}],
    }
