from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl, TypeAdapter, field_validator

from app.schemas.cards import VocabularyCardRead, VocabularyCardUpdate
from app.schemas.student_cards import StudentHomeworkRead

_edvibe_url_adapter = TypeAdapter(HttpUrl)


class TeacherLessonReviewRead(BaseModel):
    lesson_id: int
    profile_id: int
    student_name: str
    lesson_date_label: str
    summary_text: str
    homework_items: list[str]
    new_cards_count: int
    cards: list[VocabularyCardRead]


class TeacherLessonReviewListResponse(BaseModel):
    reviews: list[TeacherLessonReviewRead]


class LessonReviewRecipient(BaseModel):
    name: str
    telegram_connected: bool
    student_id: int | None = None
    delivery_status: Literal["unknown", "unlinked", "not_sent", "pending", "sent", "failed", "muted"] | None = None


class TeacherLessonReviewConfirmResponse(StudentHomeworkRead):
    recipient_count: int
    unlinked_count: int
    notification_failures: int
    recipients: list[LessonReviewRecipient]


class LessonEdvibeUpdate(BaseModel):
    edvibe_url: str | None = Field(max_length=2048)

    @field_validator("edvibe_url")
    @classmethod
    def validate_edvibe_url(cls, value: str | None) -> str | None:
        link = (value or "").strip()
        if not link:
            return None
        parsed = _edvibe_url_adapter.validate_python(link)
        if not link.lower().startswith("https://") or parsed.username or parsed.password:
            raise ValueError("Введите полную HTTPS-ссылку на задание")
        return link


class LessonReviewCardUpdate(VocabularyCardUpdate):
    id: int


class LessonReviewContent(LessonEdvibeUpdate):
    edvibe_url: str | None = Field(default=None, max_length=2048)
    summary_text: str = Field(max_length=12000)
    wins_text: str = Field(max_length=12000)
    focus_text: str = Field(max_length=12000)
    homework_items: list[str] = Field(max_length=100)


class LessonReviewDraftUpdate(LessonReviewContent):
    cards: list[LessonReviewCardUpdate] = Field(default_factory=list, max_length=300)


class TeacherLessonInfo(BaseModel):
    title: str = ""
    lesson_id: int
    profile_id: int | None
    profile_name: str | None
    meeting_id: str
    lesson_at: datetime
    status: Literal["waiting", "processing", "review", "sent", "failed", "unassigned", "legacy"]


class TeacherLessonHistory(BaseModel):
    lessons: list[TeacherLessonInfo]


class TeacherLessonDetail(TeacherLessonInfo, LessonReviewContent):
    cards: list[VocabularyCardRead]
    recipients: list[LessonReviewRecipient]
