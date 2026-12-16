from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload
from starlette.concurrency import run_in_threadpool

from app.analysis.lesson_report import format_lesson_start
from app.analysis.lesson_title import lesson_title
from app.api.student_cards import homework_to_response
from app.api.teacher_cards import get_current_teacher, get_teacher_profile_or_404
from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.models import LearningProfileMember, Lesson, LessonAnalysis, Student, StudentHomework, User, VocabularyCard
from app.repositories.student_homework import StudentHomeworkRepository
from app.repositories.vocabulary_cards import VocabularyCardRepository
from app.schemas.cards import VocabularyCardRead, VocabularyCardUpdate
from app.schemas.student_cards import StudentHomeworkListResponse, StudentHomeworkRead
from app.schemas.teacher_lesson_reviews import (
    LessonEdvibeUpdate,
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
from app.services.homework_notifications import deliver_homework_notification, homework_delivery_status
from app.telegram.notifier import TelegramBotNotifier, TelegramNotifierProtocol

router = APIRouter(prefix="/api/teacher/lesson-reviews", tags=["teacher-lesson-reviews"])
homework_router = APIRouter(prefix="/api/teacher/homework", tags=["teacher-homework"])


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


def _lesson_homework(session: Session, lesson_id: int, *, lock: bool = False) -> list[StudentHomework]:
    query = (
        select(StudentHomework)
        .options(joinedload(StudentHomework.student))
        .where(StudentHomework.lesson_id == lesson_id)
        .order_by(StudentHomework.id)
        .execution_options(populate_existing=True)
    )
    return list(session.scalars(query.with_for_update(of=StudentHomework) if lock else query))


def _delivery_recipient(homework: StudentHomework) -> LessonReviewRecipient:
    return LessonReviewRecipient(
        name=homework.student.name,
        telegram_connected=homework.student.telegram_user_id is not None,
        student_id=homework.student_id,
        delivery_status=homework_delivery_status(homework),
    )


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


def _lesson_title(lesson: Lesson) -> str:
    if lesson.review_draft is not None:
        summary = str(lesson.review_draft.get("summary_text") or "")
    else:
        summary = _summary_text(lesson.analysis) if lesson.analysis else ""
    analysis = _analysis_data(lesson.analysis) if lesson.analysis else {}
    title = str(analysis.get("title") or "")
    original = " ".join(str(analysis.get("summary") or "").split())
    if not original.startswith(" ".join(summary.split()).rstrip("…")) or not summary.strip():
        title = ""
    return lesson_title(title, summary)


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
        title=_lesson_title(lesson),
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
    if info.status == "sent":
        recipients = [_delivery_recipient(homework) for homework in _lesson_homework(session, lesson.id)]
    else:
        students = _students_for_profile(session, info.profile_id) if info.profile_id is not None else []
        recipients = [
            LessonReviewRecipient(name=student.name, telegram_connected=student.telegram_user_id is not None)
            for student in students
        ]
    content = _review_content(lesson)
    return TeacherLessonDetail(
        **info.model_dump(),
        **content.model_dump(),
        cards=[_card_to_response(card) for card in cards],
        recipients=recipients,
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


def _publish_lesson_homework(
    session: Session, teacher: User, lesson_id: int, acknowledge_legacy: bool,
) -> tuple[StudentHomeworkRead, list[int]]:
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
    homework_ids = []
    lesson_date_label = (
        format_lesson_start(lesson.started_at)
        if lesson.started_at is not None
        else lesson.created_at.strftime("%d.%m.%Y")
    )
    for student in students:
        homework = homework_repository.publish_current(
            student_id=student.id,
            learning_profile_id=lesson.learning_profile_id,
            lesson_id=lesson.id,
            lesson_date_label=lesson_date_label,
            **content.model_dump(),
            new_cards_count=published_count,
        )
        linked = student.telegram_user_id is not None
        homework.telegram_delivery_status = "pending" if linked else "unlinked"
        if linked:
            homework_ids.append(homework.id)
    lesson.published_at = datetime.now(UTC)
    lesson.legacy_review_unknown = False
    lesson.review_draft = content.model_dump()
    result = homework_to_response(homework)
    session.commit()
    return result, homework_ids


@router.post("/{lesson_id}/confirm", response_model=TeacherLessonReviewConfirmResponse)
async def confirm_lesson_review(
    lesson_id: int,
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
    notifier: Annotated[TelegramNotifierProtocol, Depends(get_telegram_notifier)],
    acknowledge_legacy: bool = False,
) -> TeacherLessonReviewConfirmResponse:
    result, homework_ids = await run_in_threadpool(
        _publish_lesson_homework, session, teacher, lesson_id, acknowledge_legacy,
    )
    for homework_id in homework_ids:
        await deliver_homework_notification(session, notifier, homework_id)
    recipients = [_delivery_recipient(item) for item in _lesson_homework(session, lesson_id)]
    return TeacherLessonReviewConfirmResponse(
        **result.model_dump(), recipient_count=len(recipients),
        unlinked_count=sum(item.delivery_status == "unlinked" for item in recipients),
        notification_failures=sum(item.delivery_status == "failed" for item in recipients),
        recipients=recipients,
    )


def _save_published_edvibe(
    session: Session, teacher: User, lesson_id: int, edvibe_url: str | None,
) -> tuple[Lesson, list[int]]:
    lesson = _get_lesson(session, teacher, lesson_id, lock=True)
    items = _lesson_homework(session, lesson_id, lock=True)
    if not items:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Материалы урока у учеников не найдены")

    lesson.review_draft = {**_review_content(lesson).model_dump(), "edvibe_url": edvibe_url}
    changed_ids = []
    for homework in items:
        if homework.edvibe_url == edvibe_url:
            continue
        homework.edvibe_url = edvibe_url
        linked = homework.student.telegram_user_id is not None
        homework.telegram_delivery_status = "pending" if linked else "unlinked"
        if linked:
            changed_ids.append(homework.id)
    session.commit()
    return lesson, changed_ids


@router.patch("/{lesson_id}/edvibe", response_model=TeacherLessonDetail)
async def update_published_edvibe(
    lesson_id: int,
    payload: LessonEdvibeUpdate,
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
    notifier: Annotated[TelegramNotifierProtocol, Depends(get_telegram_notifier)],
) -> TeacherLessonDetail:
    lesson, changed_ids = await run_in_threadpool(
        _save_published_edvibe, session, teacher, lesson_id, payload.edvibe_url,
    )
    for homework_id in changed_ids:
        await deliver_homework_notification(session, notifier, homework_id, correction=True)
    session.refresh(lesson)
    return _lesson_detail(session, lesson)


@router.post("/{lesson_id}/notifications/{student_id}/retry", response_model=LessonReviewRecipient)
async def retry_homework_notification(
    lesson_id: int,
    student_id: int,
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
    notifier: Annotated[TelegramNotifierProtocol, Depends(get_telegram_notifier)],
) -> LessonReviewRecipient:
    _get_lesson(session, teacher, lesson_id)
    homework = StudentHomeworkRepository(session).for_student_lesson(student_id, lesson_id)
    if homework is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ученик не получал этот урок")
    await deliver_homework_notification(session, notifier, homework.id)
    return _delivery_recipient(homework)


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
