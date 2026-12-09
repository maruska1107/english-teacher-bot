from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Query, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.models import Student, StudentHomework, VocabularyCard
from app.repositories.student_card_progress import StudentCardProgressRepository
from app.repositories.student_homework import StudentHomeworkRepository
from app.repositories.students import StudentRepository
from app.repositories.vocabulary_cards import VocabularyCardRepository
from app.schemas.student_cards import (
    StudentCardListResponse,
    StudentCardProgressResponse,
    StudentCardProgressUpdate,
    StudentCardRead,
    StudentHomeworkHistoryResponse,
    StudentHomeworkListResponse,
    StudentHomeworkRead,
)
from app.telegram.webapp_auth import TelegramWebAppAuthError, verify_telegram_webapp_init_data

router = APIRouter(prefix="/api/student/cards", tags=["student-cards"])
homework_router = APIRouter(prefix="/api/student/homework", tags=["student-homework"])


def get_current_student(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    x_telegram_init_data: Annotated[str | None, Header()] = None,
) -> Student:
    if not x_telegram_init_data:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Telegram WebApp initData is required")
    try:
        init_data = verify_telegram_webapp_init_data(x_telegram_init_data, settings)
    except TelegramWebAppAuthError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    student = StudentRepository(session).get_by_telegram_user_id(init_data.user.id)
    if student is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Student is not linked")
    return student


def card_to_response(card: VocabularyCard, progress_status: str) -> StudentCardRead:
    return StudentCardRead(
        id=card.id,
        lesson_id=card.lesson_id,
        term=card.term,
        translation_ru=card.translation_ru,
        example_sentence=card.example_sentence,
        status=progress_status,
        image_url=card.image_url,
        image_source_url=card.image_source_url,
        image_creator=card.image_creator,
        image_license=card.image_license,
        image_license_url=card.image_license_url,
        image_search_query=card.image_search_query,
    )


def homework_to_response(homework: StudentHomework) -> StudentHomeworkRead:
    return StudentHomeworkRead(
        lesson_id=homework.lesson_id,
        slot=homework.slot,
        lesson_date_label=homework.lesson_date_label,
        summary_text=homework.summary_text,
        wins_text=homework.wins_text,
        focus_text=homework.focus_text,
        homework_items=homework.homework_items,
        edvibe_url=homework.edvibe_url,
        new_cards_count=homework.new_cards_count,
    )


@router.get("", response_model=StudentCardListResponse)
def list_student_cards(
    session: Annotated[Session, Depends(get_db_session)],
    student: Annotated[Student, Depends(get_current_student)],
) -> StudentCardListResponse:
    cards = VocabularyCardRepository(session).list_published_for_student(student.id)
    return StudentCardListResponse(cards=[card_to_response(card, progress_status) for card, progress_status in cards])


@router.post("/{card_id}/progress", response_model=StudentCardProgressResponse)
def update_student_card_progress(
    card_id: int,
    payload: StudentCardProgressUpdate,
    session: Annotated[Session, Depends(get_db_session)],
    student: Annotated[Student, Depends(get_current_student)],
) -> StudentCardProgressResponse:
    card = VocabularyCardRepository(session).get_published_for_student(student.id, card_id)
    if card is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Card not found")
    progress = StudentCardProgressRepository(session).set_status(
        student_id=student.id,
        card_id=card.id,
        status=payload.status,
    )
    session.commit()
    return StudentCardProgressResponse(card_id=card.id, status=progress.status, review_count=progress.review_count)


@homework_router.get("", response_model=StudentHomeworkListResponse)
def list_student_homework(
    session: Annotated[Session, Depends(get_db_session)],
    student: Annotated[Student, Depends(get_current_student)],
) -> StudentHomeworkListResponse:
    items = StudentHomeworkRepository(session).current_and_previous(student.id)
    return StudentHomeworkListResponse(items=[homework_to_response(item) for item in items])


@homework_router.get("/history", response_model=StudentHomeworkHistoryResponse)
def list_student_homework_history(
    session: Annotated[Session, Depends(get_db_session)],
    student: Annotated[Student, Depends(get_current_student)],
    before_id: Annotated[int | None, Query(gt=0)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 15,
) -> StudentHomeworkHistoryResponse:
    items = StudentHomeworkRepository(session).history(student.id, before_id=before_id, limit=limit + 1)
    return StudentHomeworkHistoryResponse(
        items=[homework_to_response(item) for item in items[:limit]],
        next_before_id=items[limit - 1].id if len(items) > limit else None,
    )


@homework_router.get("/{lesson_id}", response_model=StudentHomeworkRead)
def get_student_lesson_homework(
    lesson_id: Annotated[int, Path(gt=0)],
    session: Annotated[Session, Depends(get_db_session)],
    student: Annotated[Student, Depends(get_current_student)],
) -> StudentHomeworkRead:
    homework = StudentHomeworkRepository(session).for_student_lesson(student.id, lesson_id)
    if homework is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Homework not found")
    return homework_to_response(homework)
