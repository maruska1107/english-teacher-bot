import logging
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from pydantic import ConfigDict
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.models import (
    LearningProfile,
    LearningProfileMember,
    Lesson,
    Student,
    User,
    VocabularyCard,
    ZoomMeetingSubscription,
)
from app.repositories.learning_profiles import LearningProfileRepository
from app.repositories.lessons import LessonRepository
from app.repositories.users import UserRepository
from app.repositories.vocabulary_cards import VocabularyCardRepository
from app.repositories.zoom_meeting_subscriptions import ZoomMeetingSubscriptionRepository
from app.schemas.cards import (
    BatchPublishCardsRequest,
    BatchPublishCardsResponse,
    CardImageOptionsResponse,
    CardImageSelection,
    TeacherCardProfileListResponse,
    TeacherCardProfileRead,
    TeacherGroupInviteRead,
    TeacherProfileCreateRequest,
    TeacherProfileCreateResponse,
    TeacherProfileMemberRead,
    TeacherProfileSettingsRead,
    TeacherProfileStudentInviteRead,
    TeacherProfileZoomRequest,
    TeacherZoomAuthorizationRead,
    VocabularyCardCreate,
    VocabularyCardListResponse,
    VocabularyCardRead,
    VocabularyCardUpdate,
)
from app.services.openverse_images import (
    OpenverseImageClient,
    OpenverseOperationStatus,
    TeacherOpenverseImageClientProtocol,
    build_image_query,
    enrich_card_image,
    get_openverse_image_client,
)
from app.telegram.invites import (
    build_group_invite_link,
    build_student_invite_link,
    generate_invite_token,
    hash_invite_token,
)
from app.telegram.webapp_auth import TelegramWebAppAuthError, verify_telegram_webapp_init_data
from app.zoom.meeting_links import extract_zoom_meeting_id
from app.zoom.oauth import ZoomOAuthService

router = APIRouter(prefix="/api/teacher/cards", tags=["teacher-cards"])
profiles_router = APIRouter(prefix="/api/teacher/card-profiles", tags=["teacher-card-profiles"])
logger = logging.getLogger(__name__)


class StrictCardImageSelection(CardImageSelection):
    model_config = ConfigDict(extra="forbid")


def card_to_response(card: VocabularyCard) -> VocabularyCardRead:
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


def get_current_teacher(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    x_telegram_init_data: Annotated[str | None, Header()] = None,
) -> User:
    if not x_telegram_init_data:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Telegram WebApp initData is required")
    try:
        init_data = verify_telegram_webapp_init_data(x_telegram_init_data, settings)
    except TelegramWebAppAuthError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    telegram_user_id = init_data.user.id
    users = UserRepository(session)
    teacher = users.get_by_telegram_id(telegram_user_id)
    if not users.has_teacher_access(telegram_user_id, teacher, settings):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Teacher is not allowed")
    if teacher is None:
        teacher = users.get_or_create_teacher(telegram_user_id)
        session.commit()
    return teacher


def profile_to_response(
    profile: LearningProfile, new_count: int, published_count: int, member_count: int
) -> TeacherCardProfileRead:
    return TeacherCardProfileRead(
        id=profile.id,
        name=profile.name,
        profile_type=profile.profile_type,
        new_card_count=new_count,
        published_card_count=published_count,
        member_count=member_count,
    )


def get_teacher_profile_or_404(session: Session, teacher: User, profile_id: int) -> LearningProfile:
    profile = session.get(LearningProfile, profile_id)
    if profile is None or profile.teacher_user_id != teacher.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")
    return profile


def get_teacher_draft_card_or_error(session: Session, teacher: User | int, card_id: int) -> VocabularyCard:
    teacher_id = teacher if isinstance(teacher, int) else teacher.id
    card = VocabularyCardRepository(session).get_for_teacher(teacher_id, card_id)
    if card is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Card not found")
    if card.status != "draft":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only draft cards can change images")
    return card


def _validated_persisted_https_url(value: str | None) -> str | None:
    if not value or len(value) > 2048:
        return None
    try:
        parsed = urlsplit(value)
    except ValueError:
        return None
    return value if parsed.scheme == "https" and bool(parsed.hostname) else None


def _raise_for_teacher_provider_status(provider_status: OpenverseOperationStatus) -> None:
    if provider_status is OpenverseOperationStatus.UNAVAILABLE:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Image provider unavailable")
    raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Image is unavailable")


@profiles_router.get("", response_model=TeacherCardProfileListResponse)
def list_card_profiles(
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
) -> TeacherCardProfileListResponse:
    rows = LearningProfileRepository(session).list_with_card_counts(teacher.id)
    counts = dict(session.execute(
        select(LearningProfileMember.learning_profile_id, func.count())
        .join(LearningProfile)
        .where(LearningProfile.teacher_user_id == teacher.id)
        .group_by(LearningProfileMember.learning_profile_id)
    ).all())
    profiles = [
        profile_to_response(profile, new_count, published_count, counts.get(profile.id, 0))
        for profile, new_count, published_count in rows
    ]
    return TeacherCardProfileListResponse(profiles=profiles)


def _student_invite_response(settings: Settings, student: Student) -> TeacherProfileStudentInviteRead:
    raw_token = generate_invite_token()
    student.invite_token_hash = hash_invite_token(raw_token)
    student.invite_status = "active"
    return TeacherProfileStudentInviteRead(
        name=student.name,
        invite_link=build_student_invite_link(settings.telegram_bot_username, raw_token),
    )


@profiles_router.post("", response_model=TeacherProfileCreateResponse)
def create_card_profile(
    payload: TeacherProfileCreateRequest,
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TeacherProfileCreateResponse:
    repository = LearningProfileRepository(session)
    if payload.profile_type == "individual":
        profile, student = repository.create_individual_profile(
            teacher_user_id=teacher.id,
            student_name=payload.name,
        )
        students = [_student_invite_response(settings, student)] if student.telegram_user_id is None else []
    else:
        profile = repository.create_group_profile(
            teacher_user_id=teacher.id,
            profile_name=payload.name,
            member_names=payload.member_names,
        )
        profile.group_invite_nonce = generate_invite_token()
        students = [
            _student_invite_response(settings, membership.student)
            for membership in sorted(profile.memberships, key=lambda profile_member: profile_member.student.name)
            if membership.student.telegram_user_id is None
        ]
    session.commit()
    return TeacherProfileCreateResponse(
        profile=profile_to_response(
            profile, new_count=0, published_count=0, member_count=len(profile.memberships)
        ),
        students=students,
        group_invite_link=build_group_invite_link(settings, profile),
    )


def _profile_settings(session: Session, profile: LearningProfile, settings: Settings) -> TeacherProfileSettingsRead:
    subscriptions = session.execute(
        select(ZoomMeetingSubscription.meeting_id, ZoomMeetingSubscription.learning_profile_id).where(
            ZoomMeetingSubscription.user_id == profile.teacher_user_id,
            ZoomMeetingSubscription.is_active.is_(True),
            (ZoomMeetingSubscription.learning_profile_id == profile.id)
            | ZoomMeetingSubscription.learning_profile_id.is_(None),
        ).order_by(ZoomMeetingSubscription.id)
    ).all()
    members = sorted(profile.memberships, key=lambda member: (member.student.name.casefold(), member.student.id))
    return TeacherProfileSettingsRead(
        zoom_connected=LessonRepository(session).has_zoom_connection(profile.teacher_user_id),
        zoom_meeting_ids=[meeting_id for meeting_id, profile_id in subscriptions if profile_id == profile.id],
        zoom_available_meeting_ids=[meeting_id for meeting_id, profile_id in subscriptions if profile_id is None],
        group_invite_link=build_group_invite_link(settings, profile),
        students=[TeacherProfileMemberRead(
            id=member.student.id, name=member.student.name,
            telegram_connected=member.student.telegram_user_id is not None,
        ) for member in members],
    )


@profiles_router.get("/{profile_id}/settings", response_model=TeacherProfileSettingsRead)
def get_profile_settings(
    profile_id: int,
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TeacherProfileSettingsRead:
    return _profile_settings(session, get_teacher_profile_or_404(session, teacher, profile_id), settings)


@profiles_router.post("/{profile_id}/group-invite", response_model=TeacherGroupInviteRead)
def renew_group_invitation(
    profile_id: int,
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TeacherGroupInviteRead:
    profile = session.scalar(select(LearningProfile).where(
        LearningProfile.id == profile_id,
        LearningProfile.teacher_user_id == teacher.id,
        LearningProfile.profile_type == "group",
    ).with_for_update())
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Группа не найдена")
    profile.group_invite_nonce = generate_invite_token()
    link = build_group_invite_link(settings, profile)
    if link is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Приглашения Telegram недоступны")
    session.commit()
    return TeacherGroupInviteRead(invite_link=link)


@profiles_router.post("/zoom-connect", response_model=TeacherZoomAuthorizationRead)
def get_zoom_authorization_link(
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TeacherZoomAuthorizationRead:
    try:
        url = ZoomOAuthService(session, settings).build_authorization_url(teacher)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Подключение Zoom недоступно",
        ) from exc
    return TeacherZoomAuthorizationRead(authorization_url=url)


@profiles_router.put("/{profile_id}/zoom", response_model=TeacherProfileSettingsRead)
def attach_profile_zoom(
    profile_id: int,
    payload: TeacherProfileZoomRequest,
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TeacherProfileSettingsRead:
    profile = get_teacher_profile_or_404(session, teacher, profile_id)
    meeting_id = extract_zoom_meeting_id(payload.meeting_url) if payload.meeting_url is not None else payload.meeting_id
    if meeting_id is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Проверьте ссылку Zoom")
    repository = ZoomMeetingSubscriptionRepository(session)
    session.scalar(select(User.id).where(User.id == teacher.id).with_for_update())
    existing = repository.active_for_user_and_meeting(teacher.id, meeting_id, lock=True)
    if existing is not None and existing.learning_profile_id not in {None, profile.id}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Эта конференция привязана к другому профилю")
    if payload.meeting_url is not None:
        repository.upsert_for_user(teacher.id, meeting_id, payload.meeting_url, profile.id)
    elif existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Сохранённая конференция не найдена")
    else:
        existing.learning_profile_id = profile.id
    session.execute(update(Lesson).where(
        Lesson.teacher_user_id == teacher.id,
        Lesson.meeting_id == meeting_id,
        Lesson.learning_profile_id.is_(None),
        Lesson.processing_status.in_(["pending", "waiting_transcript"]),
    ).values(learning_profile_id=profile.id))
    session.commit()
    return _profile_settings(session, profile, settings)


@profiles_router.delete("/{profile_id}/zoom/{meeting_id}", response_model=TeacherProfileSettingsRead)
def detach_profile_zoom(
    profile_id: int,
    meeting_id: str,
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TeacherProfileSettingsRead:
    profile = get_teacher_profile_or_404(session, teacher, profile_id)
    subscription = ZoomMeetingSubscriptionRepository(session).active_for_user_and_meeting(
        teacher.id, meeting_id, lock=True,
    )
    if subscription is None or subscription.learning_profile_id != profile.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Конференция не найдена в этом профиле")
    subscription.is_active = False
    session.commit()
    return _profile_settings(session, profile, settings)


@profiles_router.post("/{profile_id}/students/{student_id}/invite", response_model=TeacherProfileStudentInviteRead)
def renew_student_invitation(
    profile_id: int,
    student_id: int,
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TeacherProfileStudentInviteRead:
    profile = get_teacher_profile_or_404(session, teacher, profile_id)
    student = session.scalar(select(Student).join(LearningProfileMember).where(
        LearningProfileMember.learning_profile_id == profile.id,
        Student.id == student_id,
        Student.teacher_user_id == teacher.id,
    ).with_for_update(of=Student))
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ученик не найден в этом профиле")
    if student.telegram_user_id is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ученик уже подключён к Telegram")
    invite = _student_invite_response(settings, student)
    session.commit()
    return invite


@router.get("", response_model=VocabularyCardListResponse)
def list_cards(
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
    profile_id: Annotated[int | None, Query()] = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
) -> VocabularyCardListResponse:
    cards = VocabularyCardRepository(session).list_for_teacher(
        teacher_user_id=teacher.id,
        learning_profile_id=profile_id,
        status=status_filter,
    )
    return VocabularyCardListResponse(cards=[card_to_response(card) for card in cards])


@router.post("", response_model=VocabularyCardRead)
async def create_card(
    payload: VocabularyCardCreate,
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
    settings: Annotated[Settings, Depends(get_settings)],
    image_client: Annotated[OpenverseImageClient, Depends(get_openverse_image_client)],
) -> VocabularyCardRead:
    get_teacher_profile_or_404(session, teacher, payload.learning_profile_id)
    card = VocabularyCardRepository(session).create_manual_draft_card(teacher.id, payload)
    image_query = build_image_query(card)
    session.commit()
    await enrich_card_image(session, card, settings, image_client, query=image_query)
    return card_to_response(card)


@router.patch("/{card_id}", response_model=VocabularyCardRead)
def update_card(
    card_id: int,
    payload: VocabularyCardUpdate,
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
) -> VocabularyCardRead:
    repository = VocabularyCardRepository(session)
    card = repository.get_for_teacher(teacher.id, card_id)
    if card is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Card not found")
    card = repository.update_card(card, payload)
    session.commit()
    return card_to_response(card)


@router.get("/{card_id}/image-options", response_model=CardImageOptionsResponse)
async def list_card_image_options(
    card_id: int,
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
    image_client: Annotated[TeacherOpenverseImageClientProtocol, Depends(get_openverse_image_client)],
    offset: Annotated[int, Query()] = 0,
) -> CardImageOptionsResponse:
    teacher_id = teacher.id
    card = get_teacher_draft_card_or_error(session, teacher_id, card_id)
    clamped_offset = min(max(offset, 0), 300)
    query = card.image_search_query or build_image_query(card)
    current_image_url = _validated_persisted_https_url(card.image_url)
    current_source_url = _validated_persisted_https_url(card.image_source_url)
    session.rollback()

    options = []
    seen_image_ids: set[str] = set()
    seen_image_urls: set[str] = set()
    seen_source_urls: set[str] = set()
    page_offset = clamped_offset
    pages_consumed = 0
    while page_offset <= 300 and pages_consumed < 5 and len(options) < 3:
        try:
            result = await image_client.search_strict(query, offset=page_offset, limit=3)
        except Exception as exc:
            logger.warning("Teacher image options lookup failed: %s", type(exc).__name__)
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Image provider unavailable") from exc

        get_teacher_draft_card_or_error(session, teacher_id, card_id)
        pages_consumed += 1
        page_offset += 3
        if result.status is not OpenverseOperationStatus.OK:
            _raise_for_teacher_provider_status(result.status)
        candidates = result.value or []
        for candidate in candidates:
            if candidate.image_url == current_image_url or candidate.source_url == current_source_url:
                continue
            if (
                candidate.image_id in seen_image_ids
                or candidate.image_url in seen_image_urls
                or candidate.source_url in seen_source_urls
            ):
                continue
            seen_image_ids.add(candidate.image_id)
            seen_image_urls.add(candidate.image_url)
            seen_source_urls.add(candidate.source_url)
            options.append(candidate)
            if len(options) == 3:
                break
        if not candidates or len(options) == 3 or page_offset > 300:
            break
        session.rollback()

    session.rollback()
    if not options:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="No suitable images found")
    return CardImageOptionsResponse(options=options, next_offset=page_offset)


@router.put("/{card_id}/image", response_model=VocabularyCardRead)
async def select_card_image(
    card_id: int,
    payload: StrictCardImageSelection,
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
    image_client: Annotated[TeacherOpenverseImageClientProtocol, Depends(get_openverse_image_client)],
) -> VocabularyCardRead:
    teacher_id = teacher.id
    card = get_teacher_draft_card_or_error(session, teacher_id, card_id)
    query = card.image_search_query or build_image_query(card)
    session.rollback()
    try:
        result = await image_client.get_strict(payload.image_id)
    except Exception as exc:
        logger.warning("Teacher image selection lookup failed: %s", type(exc).__name__)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Image provider unavailable") from exc
    card = get_teacher_draft_card_or_error(session, teacher_id, card_id)
    candidate = result.value
    if result.status is not OpenverseOperationStatus.OK or candidate is None:
        _raise_for_teacher_provider_status(result.status)
    assert candidate is not None
    VocabularyCardRepository(session).set_image(card, candidate, query)
    session.commit()
    return card_to_response(card)


@router.delete("/{card_id}/image", response_model=VocabularyCardRead)
def clear_card_image(
    card_id: int,
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
) -> VocabularyCardRead:
    card = get_teacher_draft_card_or_error(session, teacher, card_id)
    VocabularyCardRepository(session).clear_image(card)
    session.commit()
    return card_to_response(card)


@router.delete("/{card_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_card(
    card_id: int,
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
) -> Response:
    repository = VocabularyCardRepository(session)
    card = repository.get_for_teacher(teacher.id, card_id)
    if card is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Card not found")
    repository.delete_card(card)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/publish-batch", response_model=BatchPublishCardsResponse)
def publish_batch(
    payload: BatchPublishCardsRequest,
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
) -> BatchPublishCardsResponse:
    get_teacher_profile_or_404(session, teacher, payload.learning_profile_id)
    published_count = VocabularyCardRepository(session).publish_draft_cards_for_profile(
        teacher_user_id=teacher.id,
        learning_profile_id=payload.learning_profile_id,
    )
    session.commit()
    return BatchPublishCardsResponse(published_count=published_count)


@router.post("/{card_id}/publish", response_model=VocabularyCardRead)
def publish_card(
    card_id: int,
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
) -> VocabularyCardRead:
    return _set_card_status(session=session, teacher=teacher, card_id=card_id, card_status="published")


@router.post("/{card_id}/archive", response_model=VocabularyCardRead)
def archive_card(
    card_id: int,
    session: Annotated[Session, Depends(get_db_session)],
    teacher: Annotated[User, Depends(get_current_teacher)],
) -> VocabularyCardRead:
    return _set_card_status(session=session, teacher=teacher, card_id=card_id, card_status="archived")


def _set_card_status(session: Session, teacher: User, card_id: int, card_status: str) -> VocabularyCardRead:
    repository = VocabularyCardRepository(session)
    card = repository.get_for_teacher(teacher.id, card_id)
    if card is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Card not found")
    card = repository.set_status(card, card_status)
    session.commit()
    return card_to_response(card)
