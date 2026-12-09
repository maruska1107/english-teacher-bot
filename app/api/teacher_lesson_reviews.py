import logging
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

from app.api.student_cards import homework_to_response
from app.api.teacher_cards import get_current_teacher, get_teacher_profile_or_404
from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.models import LearningProfileMember, Lesson, LessonAnalysis, Student, StudentHomework, User, VocabularyCard
from app.repositories.student_homework import StudentHomeworkRepository
from app.repositories.vocabulary_cards import VocabularyCardRepository
from app.schemas.cards import VocabularyCardRead, VocabularyCardUpdate
from app.schemas.student_cards import StudentHomeworkListResponse
from app.schemas.teacher_lesson_reviews import (
    LessonReviewContent,
    LessonReviewDraftUpdate,
    LessonReviewRecipient,
    TeacherLessonDetail,
    TeacherLessonHistory,
    TeacherLessonInfo,
    TeacherLessonReviewConfirmResponse,
    TeacherLessonReviewListResponse,
    TeacherLessonReviewRead,
)
from app.telegram.messages import STUDENT_HOMEWORK_READY_TEXT_TEMPLATE
from app.telegram.notifier import TelegramBotNotifier, TelegramNotifierProtocol
from app.telegram.webapp_links import student_lesson_url

router = APIRouter(prefix="/api/teacher/lesson-reviews", tags=["teacher-lesson-reviews"])
homework_router = APIRouter(prefix="/api/teacher/homework", tags=["teacher-homework"])
logger = logging.getLogger(__name__)


def get_telegram_notifier(settings: Annotated[Settings, Depends(get_settings)]) -> TelegramNotifierProtocol:
    return TelegramBotNotifier(settings)


def _analysis_data(analysis: LessonAnalysis) -> dict[str, Any]:
    return analysis.analysis_json or {}


def _homework_items(analysis: LessonAnalysis) -> list[str]:
    data = _analysis_data(analysis)
    return [str(item).strip() for item in data.get("homework", []) if str(item).strip()]


def _summary_text(analysis: LessonAnalysis) -> str:
    data = _analysis_data(analysis)
    summary = str(data.get("summary") or "").strip()
    return summary or analysis.student_message.strip()


def _wins_text(analysis: LessonAnalysis) -> str:
    strengths = _analysis_data(analysis).get("strengths", [])
    return "\n".join(str(item).strip() for item in strengths if str(item).strip())


def _focus_text(analysis: LessonAnalysis) -> str:
    mistakes = _analysis_data(analysis).get("mistakes", [])
    lines: list[str] = []
    for mistake in mistakes:
        if not isinstance(mistake, dict):
            continue
        quote = str(mistake.get("quote") or "").strip()
        correction = str(mistake.get("correction") or "").strip()
        explanation = str(mistake.get("explanation") or "").strip()
        if quote:
            lines.append(f"❌ {quote}")
        if correction:
            lines.append(f"✅ {correction}")
        if explanation:
            lines.append(explanation)
    return "\n".join(lines)


def _lesson_cards(session: Session, lesson_id: int, card_status: str) -> list[VocabularyCard]:
    return list(
        session.scalars(
            select(VocabularyCard)
            .where(VocabularyCard.lesson_id == lesson_id, VocabularyCard.status == card_status)
            .order_by(VocabularyCard.created_at.desc(), VocabularyCard.id.desc())
        )
    )


def _card_to_response(card: VocabularyCard) -> VocabularyCardRead:
    return VocabularyCardRead(
        id=card.id,
        learning_profile_id=card.learning_profile_id,
        term=card.term,
        translation_ru=card.translation_ru,
        definition_en=card.definition_en,
        example_sentence=card.example_sentence,
        source_phrase=card.source_phrase,
        level=card.level,
        status=card.status,
        image_url=card.image_url,
        image_source_url=card.image_source_url,
        image_creator=card.image_creator,
        image_license=card.image_license,
        image_license_url=card.image_license_url,
        image_search_query=card.image_search_query,
    )


def _student_for_profile(session: Session, profile_id: int) -> Student | None:
    return session.scalar(
        select(Student)
        .join(LearningProfileMember, LearningProfileMember.student_id == Student.id)
        .where(LearningProfileMember.learning_profile_id == profile_id)
        .order_by(Student.id)
        .limit(1)
    )


def _students_for_profile(session: Session, profile_id: int, *, lock: bool = False) -> list[Student]:
    query = (
        select(Student)
        .join(LearningProfileMember, LearningProfileMember.student_id == Student.id)
        .where(LearningProfileMember.learning_profile_id == profile_id)
        .order_by(Student.id)
    )
    return list(session.scalars(query.with_for_update(of=Student) if lock else query))


async def _notify_students_homework_ready(
    notifier: TelegramNotifierProtocol,
    chat_ids: list[int],
    lesson_id: int,
    published_count: int,
    edvibe_url: str | None,
) -> int:
    text = STUDENT_HOMEWORK_READY_TEXT_TEMPLATE.format(card_count=published_count)
    buttons = [[InlineKeyboardButton("Открыть ДЗ и карточки", web_app=WebAppInfo(student_lesson_url(lesson_id)))]]
    if edvibe_url:
        buttons.append([InlineKeyboardButton("Открыть задание в Edvibe", url=edvibe_url)])
    reply_markup = InlineKeyboardMarkup(buttons)
    failures = 0
    for chat_id in chat_ids:
        try:
            await notifier.send_message(chat_id, text, reply_markup=reply_markup)
        except Exception as exc:
            failures += 1
            logger.warning("Student notification for lesson %s failed: %s", lesson_id, type(exc).__name__)
    return failures


def _is_published(session: Session, lesson: Lesson) -> bool:
    if lesson.published_at is not None:
        return True
    snapshot = select(StudentHomework.id).where(StudentHomework.lesson_id == lesson.id).limit(1)
    return session.scalar(snapshot) is not None


def _review_content(lesson: Lesson) -> LessonReviewContent:
    if lesson.review_draft is not None:
        return LessonReviewContent.model_validate(lesson.review_draft)
    analysis = lesson.analysis
    if analysis is None:
        return LessonReviewContent(summary_text="", wins_text="", focus_text="", homework_items=[])
    return LessonReviewContent(
        summary_text=_summary_text(analysis),
        wins_text=_wins_text(analysis),
        focus_text=_focus_text(analysis),
        homework_items=_homework_items(analysis),
    )


def _review_to_response(session: Session, analysis: LessonAnalysis) -> TeacherLessonReviewRead | None:
    lesson = analysis.lesson
    if lesson.learning_profile is None or not lesson.learning_profile.memberships:
        return None
    content = _review_content(lesson)
    cards = _lesson_cards(session, lesson.id, "draft")
    return TeacherLessonReviewRead(
        lesson_id=lesson.id,
        profile_id=lesson.learning_profile_id,
        student_name=lesson.learning_profile.name,
        lesson_date_label="После урока",
        summary_text=content.summary_text,
        homework_items=content.homework_items,
        new_cards_count=len(cards),
        cards=[_card_to_response(card) for card in cards],
    )


def _lesson_info(session: Session, lesson: Lesson) -> TeacherLessonInfo:
    if _is_published(session, lesson):
        phase = "sent"
    elif lesson.legacy_review_unknown:
        phase = "legacy"
    elif lesson.analysis is not None:
        phase = "review" if lesson.learning_profile_id is not None else "unassigned"
    elif lesson.processing_status == "waiting_transcript":
        phase = "waiting"
    elif lesson.processing_status == "failed":
        phase = "failed"
    else:
        phase = "processing"
    lesson_at = lesson.started_at or lesson.created_at
    return TeacherLessonInfo(
        lesson_id=lesson.id,
        profile_id=lesson.learning_profile_id,
        profile_name=lesson.learning_profile.name if lesson.learning_profile is not None else None,
        meeting_id=lesson.meeting_id,
        lesson_at=lesson_at if lesson_at.tzinfo else lesson_at.replace(tzinfo=UTC),
        status=phase,
    )


def _get_lesson(session: Session, teacher: User, lesson_id: int, *, lock: bool = False) -> Lesson:
    query = select(Lesson).where(Lesson.id == lesson_id, Lesson.teacher_user_id == teacher.id)
    lesson = session.scalar(query.with_for_update() if lock else query)
    if lesson is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson review not found")
    return lesson


def _lesson_detail(session: Session, lesson: Lesson) -> TeacherLessonDetail:
    info = _lesson_info(session, lesson)
    cards = _lesson_cards(session, lesson.id, "published" if info.status == "sent" else "draft")
    students = _students_for_profile(session, info.profile_id) if info.profile_id is not None else []
    return TeacherLessonDetail(
        **info.model_dump(),
        **_review_content(lesson).model_dump(),
        cards=[_card_to_response(card) for card in cards],
        recipients=[LessonReviewRecipient(name=student.name, telegram_connected=student.telegram_user_id is not None)
                    for student in students],
    )


@router.get("", response_model=TeacherLessonReviewListResponse)
def list_lesson_reviews(
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
) -> TeacherLessonReviewListResponse:
    analyses = session.scalars(
        select(LessonAnalysis)
        .join(Lesson)
        .where(Lesson.teacher_user_id == teacher.id)
        .where(Lesson.learning_profile_id.is_not(None))
        .order_by(Lesson.created_at.desc(), Lesson.id.desc())
    ).all()
    reviews = []
    for analysis in analyses:
        if analysis.lesson.legacy_review_unknown or _is_published(session, analysis.lesson):
            continue
        review = _review_to_response(session, analysis)
        if review is not None:
            reviews.append(review)
    return TeacherLessonReviewListResponse(reviews=reviews)


@router.get("/history", response_model=TeacherLessonHistory)
def lesson_history(
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
    profile_id: int | None = None,
) -> TeacherLessonHistory:
    query = (
        select(Lesson)
        .options(joinedload(Lesson.learning_profile), joinedload(Lesson.analysis))
        .where(Lesson.teacher_user_id == teacher.id)
        .order_by(func.coalesce(Lesson.started_at, Lesson.created_at).desc(), Lesson.id.desc())
    )
    if profile_id is not None:
        get_teacher_profile_or_404(session, teacher, profile_id)
        query = query.where(Lesson.learning_profile_id == profile_id)
    return TeacherLessonHistory(lessons=[_lesson_info(session, lesson) for lesson in session.scalars(query)])


@router.get("/{lesson_id}", response_model=TeacherLessonDetail)
def lesson_detail(
    lesson_id: int,
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
) -> TeacherLessonDetail:
    return _lesson_detail(session, _get_lesson(session, teacher, lesson_id))


@router.patch("/{lesson_id}/draft", response_model=TeacherLessonDetail)
def save_lesson_draft(
    lesson_id: int,
    payload: LessonReviewDraftUpdate,
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
) -> TeacherLessonDetail:
    lesson = _get_lesson(session, teacher, lesson_id, lock=True)
    if _lesson_info(session, lesson).status not in {"review", "legacy"}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Этот урок нельзя редактировать")
    cards = {card.id: card for card in _lesson_cards(session, lesson.id, "draft")}
    repository = VocabularyCardRepository(session)
    for edit in payload.cards:
        if edit.id not in cards:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Карточка уже изменилась. Обновите урок.")
        update = VocabularyCardUpdate.model_validate(edit.model_dump(exclude={"id"}, exclude_unset=True))
        repository.update_card(cards[edit.id], update)
    lesson.review_draft = {
        **(lesson.review_draft or {}),
        **payload.model_dump(exclude={"cards"}, exclude_unset=True),
    }
    session.commit()
    return _lesson_detail(session, lesson)


@router.post("/{lesson_id}/confirm", response_model=TeacherLessonReviewConfirmResponse)
async def confirm_lesson_review(
    lesson_id: int,
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
    notifier: Annotated[TelegramNotifierProtocol, Depends(get_telegram_notifier)],
    acknowledge_legacy: bool = False,
) -> TeacherLessonReviewConfirmResponse:
    lesson = _get_lesson(session, teacher, lesson_id, lock=True)
    if lesson.analysis is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson review not found")
    if lesson.learning_profile_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")
    if _is_published(session, lesson):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Lesson review already sent")
    if lesson.legacy_review_unknown and not acknowledge_legacy:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Подтвердите отправку урока из старой истории")
    students = _students_for_profile(session, lesson.learning_profile_id, lock=True)
    if not students:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")

    content = _review_content(lesson)
    published_count = VocabularyCardRepository(session).publish_draft_cards_for_lesson(teacher.id, lesson.id)
    homework_repository = StudentHomeworkRepository(session)
    homework = None
    for student in students:
        homework = homework_repository.publish_current(
            student_id=student.id,
            learning_profile_id=lesson.learning_profile_id,
            lesson_id=lesson.id,
            lesson_date_label=(lesson.started_at or lesson.created_at).strftime("%d.%m.%Y"),
            **content.model_dump(),
            new_cards_count=published_count,
        )
    assert homework is not None
    chat_ids = [student.telegram_user_id for student in students if student.telegram_user_id is not None]
    lesson.published_at = datetime.now(UTC)
    lesson.legacy_review_unknown = False
    lesson.review_draft = content.model_dump()
    result = homework_to_response(homework)
    session.commit()
    failures = await _notify_students_homework_ready(notifier, chat_ids, lesson_id, published_count, content.edvibe_url)
    return TeacherLessonReviewConfirmResponse(
        **result.model_dump(), recipient_count=len(students), unlinked_count=len(students) - len(chat_ids),
        notification_failures=failures,
    )


def _get_review_draft_card_or_404(session: Session, teacher: User, card_id: int) -> VocabularyCard:
    card = session.scalar(
        select(VocabularyCard)
        .join(Lesson, Lesson.id == VocabularyCard.lesson_id)
        .where(
            VocabularyCard.id == card_id,
            VocabularyCard.teacher_user_id == teacher.id,
            VocabularyCard.status == "draft",
            Lesson.teacher_user_id == teacher.id,
        )
        .with_for_update(of=Lesson)
    )
    if card is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review card not found")
    return card


@router.patch("/cards/{card_id}", response_model=VocabularyCardRead)
def update_review_card(
    card_id: int,
    payload: VocabularyCardUpdate,
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
) -> VocabularyCardRead:
    card = _get_review_draft_card_or_404(session, teacher, card_id)
    updated = VocabularyCardRepository(session).update_card(card, payload)
    session.commit()
    return _card_to_response(updated)


@router.delete("/cards/{card_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_review_card(
    card_id: int,
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
) -> Response:
    card = _get_review_draft_card_or_404(session, teacher, card_id)
    VocabularyCardRepository(session).delete_card(card)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@homework_router.get("", response_model=StudentHomeworkListResponse)
def list_teacher_homework(
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
    profile_id: Annotated[int, Query()],
) -> StudentHomeworkListResponse:
    profile = get_teacher_profile_or_404(session, teacher, profile_id)
    student = _student_for_profile(session, profile.id)
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")
    items = StudentHomeworkRepository(session).current_and_previous(student.id)
    return StudentHomeworkListResponse(items=[homework_to_response(item) for item in items])
