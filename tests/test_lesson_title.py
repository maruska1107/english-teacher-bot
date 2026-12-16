from app.analysis.lesson_title import lesson_title
from app.prompts.lesson_analysis import LESSON_ANALYSIS_PROMPT_TEMPLATE
from app.schemas.analysis import LessonAnalysisResult


def test_title_and_summary_are_separate():
    prompt = LESSON_ANALYSIS_PROMPT_TEMPLATE.format(
        profile_context="group", addressing_rules="plural", transcript="test {transcript}"
    )
    assert "36 символов" in prompt
    assert "test {transcript}" in prompt
    result = LessonAnalysisResult(title="Past Simple в поездках", summary="Обсудили дорогу и жильё.")
    assert result.model_dump()["title"] == "Past Simple в поездках"
    assert result.summary == "Обсудили дорогу и жильё."


def test_existing_lesson_keeps_full_summary():
    old = LessonAnalysisResult(summary="Практиковали Past Simple в диалоге о поездках. Обсудили дорогу.")
    assert lesson_title(old.title, old.summary) == "Past Simple в диалоге"
    assert old.summary.endswith("Обсудили дорогу.")
    assert lesson_title("", "") == ""


def test_overlong_title_stops_at_word_boundary():
    title = lesson_title("Сегодня мы обсуждали путешествия и достопримечательности Лондона", "")
    assert len(title) <= 36
    assert len(title.split()) <= 5
    assert not title.endswith(" и")
    assert lesson_title("x" * 60, "Заказ в кафе") == "Заказ в кафе"
