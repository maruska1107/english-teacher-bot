from datetime import UTC, datetime

from app.analysis.lesson_report import format_lesson_report
from app.schemas.teacher_lesson_reviews import LessonReviewContent
from app.telegram.lesson_reports import format_telegram_report

DEMO_LESSON_AT = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
DEMO_REVIEW = LessonReviewContent(
    summary_text=(
        "Практиковали Past Simple в диалоге о поездках. "
        "Обсудили дорогу, жильё и планы на следующий день."
    ),
    wins_text="Уточняли детали поездки и использовали look forward to в диалоге.",
    focus_text=(
        "• Порядок слов в вопросе\n"
        "Where you went? → Where did you go?\n"
        "В вопросе с where ставим did перед подлежащим. После did глагол go возвращается в начальную форму.\n"
        "Для тренировки — Where did you stay? What did you visit?\n\n"
        "• Глагол после didn’t\n"
        "I didn't took a taxi. → I didn't take a taxi.\n"
        "В отрицании прошедшее время уже выражено через didn't. Основной глагол остаётся в начальной форме.\n"
        "Для тренировки — I didn't take a taxi. I didn't book a room.\n\n"
        "• Was и were\n"
        "We was near the station. → We were near the station.\n"
        "С we, you и they в прошедшем времени используем were.\n"
        "Для тренировки — We were near the station. They were near the hotel."
    ),
    homework_items=["Написать два вопроса с did о прошлой поездке."],
)


def demo_report_text() -> str:
    report = f"Speaking B1\n\n{format_lesson_report(DEMO_REVIEW)}"
    return format_telegram_report("Демо-отчёт по уроку", report, DEMO_LESSON_AT)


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
        "lesson_at": DEMO_LESSON_AT.isoformat(),
        "status": "review",
        "cards": [
            {"id": card_id, "term": term, "translation_ru": translation, "example_sentence": example}
            for card_id, (term, translation, example) in enumerate(entries, start=1)
        ],
        "recipients": [{"student_id": 1, "name": "Демо-ученик", "telegram_connected": False}],
    }
