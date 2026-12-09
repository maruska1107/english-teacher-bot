from collections.abc import Iterator
from typing import Protocol

from app.models import LessonAnalysis
from app.telegram.webapp_links import teacher_lesson_url


class LessonReportGateway(Protocol):
    async def send_message(self, chat_id: int, text: str) -> int | None: ...

    async def send_webapp_button(self, chat_id: int, text: str, button_text: str, webapp_url: str) -> None: ...


def split_message(text: str, limit: int = 3500) -> Iterator[str]:
    while len(text) > limit:
        end = text.rfind("\n", 0, limit + 1)
        if end <= 0:
            end = limit
        yield text[:end]
        text = text[end:].lstrip("\n")
    if text:
        yield text


async def send_lesson_report(
    gateway: LessonReportGateway, chat_id: int, analysis: LessonAnalysis, *, title: str = "Отчёт по уроку готов",
) -> None:
    lesson = analysis.lesson
    messages = split_message(f"{title}\n\n{analysis.teacher_report}")
    first = next(messages)
    if lesson.learning_profile_id is None:
        await gateway.send_message(chat_id, first)
    else:
        button = "Открыть урок" if lesson.published_at is not None else "Проверить урок"
        await gateway.send_webapp_button(chat_id, first, button, teacher_lesson_url(lesson.id))
    for message in messages:
        await gateway.send_message(chat_id, message)
