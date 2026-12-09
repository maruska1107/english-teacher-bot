from collections.abc import Iterator
from datetime import datetime
from html import escape
from typing import Protocol

from app.analysis.lesson_report import REPORT_HEADINGS, format_lesson_start
from app.models import LessonAnalysis
from app.prompts.lesson_analysis import PROMPT_VERSION
from app.telegram.webapp_links import teacher_lesson_url


class LessonReportGateway(Protocol):
    async def send_message(self, chat_id: int, text: str, *, parse_mode: str | None = None) -> int | None: ...

    async def send_webapp_button(
        self, chat_id: int, text: str, button_text: str, webapp_url: str, *, parse_mode: str | None = None,
    ) -> None: ...


def split_message(text: str, limit: int = 3500) -> Iterator[str]:
    while len(text) > limit:
        end = text.rfind("\n", 0, limit + 1)
        if end <= 0:
            end = limit
        yield text[:end]
        text = text[end:].lstrip("\n")
    if text:
        yield text


def format_telegram_report(title: str, report: str, started_at: datetime | None) -> str:
    time_label = format_lesson_start(started_at) if started_at is not None else ""
    lines = [f"<b>{escape(title)}</b>"]
    if time_label:
        lines.append(f"<i>{time_label}</i>")
    lines.append("")

    header_bytes = len(f"{title}\n{time_label}".encode("utf-16-le"))
    available_bytes = 7000 - header_bytes - 8
    encoded_report = report.encode("utf-16-le")
    if len(encoded_report) > available_bytes:
        report = encoded_report[:available_bytes].decode("utf-16-le", errors="ignore").rstrip() + "\n…"

    in_errors = False
    for line in report.splitlines():
        if line in REPORT_HEADINGS:
            in_errors = line == "Разбор ошибок"
            lines.append(f"<b>{escape(line)}</b>")
        elif in_errors and line.startswith("• "):
            lines.append(f"• <b>{escape(line[2:])}</b>")
        elif in_errors and " → " in line:
            quote, correction = line.split(" → ", 1)
            lines.append(f"{escape(quote)} → <b>{escape(correction)}</b>")
        elif in_errors and line.startswith("Для тренировки — "):
            lines.append(f"<i>Для тренировки</i> — {escape(line.removeprefix('Для тренировки — '))}")
        else:
            lines.append(escape(line))
    return "\n".join(lines)


async def send_lesson_report(
    gateway: LessonReportGateway, chat_id: int, analysis: LessonAnalysis, *, title: str = "Отчёт по уроку готов",
) -> None:
    lesson = analysis.lesson
    time_label = f"\n{format_lesson_start(lesson.started_at)}" if lesson.started_at is not None else ""
    text = f"{title}{time_label}\n\n{analysis.teacher_report}"
    options = {}
    if analysis.prompt_version == PROMPT_VERSION:
        messages = iter((format_telegram_report(title, analysis.teacher_report, lesson.started_at),))
        options = {"parse_mode": "HTML"}
    else:
        messages = split_message(text)

    first = next(messages)
    if lesson.learning_profile_id is None:
        await gateway.send_message(chat_id, first, **options)
    else:
        button = "Открыть урок" if lesson.published_at is not None else "Проверить урок"
        await gateway.send_webapp_button(chat_id, first, button, teacher_lesson_url(lesson.id), **options)
    for message in messages:
        await gateway.send_message(chat_id, message)
