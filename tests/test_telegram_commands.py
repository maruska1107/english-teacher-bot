from datetime import UTC, datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.db.base import Base
from app.models import (
    LearningProfile,
    Lesson,
    LessonAnalysis,
    Student,
    StudentHomework,
    User,
    VocabularyCard,
    ZoomMeetingSubscription,
    ZoomToken,
)
from app.schemas.cards import CardImageCandidate
from app.telegram.commands import TelegramCommandService
from app.telegram.invites import build_group_invite_link, generate_invite_token, hash_invite_token
from app.telegram.messages import CARD_REVIEW_WEBAPP_TEXT, START_CONNECT_TEXT, START_NOTICE_TEXT


class FakeTelegramGateway:
    def __init__(self) -> None:
        self.sent_messages: list[tuple[int, str]] = []
        self.markups: list[object] = []
        self.webapp_buttons: list[tuple[int, str, str, str]] = []
        self.webapp_parse_modes: list[str | None] = []
        self.inline_buttons: list[tuple[int, str, list[tuple[str, str]]]] = []

    async def send_message(self, chat_id: int, text: str, reply_markup=None, *, parse_mode: str | None = None) -> None:
        self.sent_messages.append((chat_id, text))
        self.markups.append(reply_markup)

    async def send_webapp_button(
        self, chat_id: int, text: str, button_text: str, webapp_url: str, *, parse_mode: str | None = None,
    ) -> None:
        self.webapp_buttons.append((chat_id, text, button_text, webapp_url))
        self.webapp_parse_modes.append(parse_mode)

    async def send_inline_buttons(self, chat_id: int, text: str, buttons: list[tuple[str, str]]) -> None:
        self.inline_buttons.append((chat_id, text, buttons))


class FakeSeedImageClient:
    def __init__(self) -> None:
        self.queries: list[str] = []

    async def search(self, query: str, offset: int = 0, limit: int = 3) -> list[CardImageCandidate]:
        self.queries.append(query)
        image_number = len(self.queries)
        return [
            CardImageCandidate(
                image_id=f"seed-{image_number}",
                image_url=f"https://images.example.com/{image_number}.jpg",
                source_url=f"https://images.example.com/source/{image_number}",
                creator="Seed photographer",
                license="by",
                license_url="https://creativecommons.org/licenses/by/4.0/",
            )
        ]

    async def get(self, image_id: str) -> CardImageCandidate | None:
        return None


def make_session() -> Session:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    return session_factory()


def make_settings(**overrides) -> Settings:
    defaults = {
        "app_env": "test",
        "allowed_telegram_teacher_ids": "1001,1002",
        "telegram_admin_id": 9001,
        "zoom_client_id": "zoom-client-id",
        "zoom_client_secret": "zoom-client-secret",
        "zoom_redirect_uri": "https://bot.example.com/api/zoom/oauth/callback",
        "telegram_bot_username": "EnglishTutorHelperAIBot",
        "openverse_images_enabled": False,
    }
    defaults.update(overrides)
    return Settings(**defaults)


async def test_start_creates_allowed_teacher_and_includes_ai_notice():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(session=session, gateway=gateway, settings=make_settings())

    await service.handle_start(telegram_user_id=1001, chat_id=555)

    user = session.query(User).filter_by(telegram_user_id=1001).one()
    assert user.role == "teacher"
    assert user.is_active is True
    assert gateway.sent_messages == [(555, START_NOTICE_TEXT), (555, START_CONNECT_TEXT)]
    assert "уведомить учеников" in gateway.sent_messages[0][1]
    assert "искусственного интеллекта" in gateway.sent_messages[0][1]
    assert "данные" in gateway.sent_messages[0][1].lower()
    assert gateway.markups[0].is_persistent is True
    assert gateway.markups[1].inline_keyboard[0][0].callback_data == "ui:connect_zoom"


async def test_public_start_creates_teacher_with_access_to_zoom_and_own_reports():
    session = make_session()
    gateway = FakeTelegramGateway()
    settings = make_settings(public_teacher_registration_enabled=True)
    service = TelegramCommandService(session, gateway, settings)

    assert not await service.handle_start(7777, -222)
    assert session.query(User).count() == 0
    assert await service.handle_start(7777, 7777)
    assert await service.handle_start(7777, 7777)
    assert session.query(User).filter_by(telegram_user_id=7777, role="teacher").count() == 1
    await service.handle_connect_zoom(7777, 7777)
    assert gateway.sent_messages[-1][1].startswith("Подключите Zoom по ссылке:")
    await service.handle_last_report(7777, 7777)
    assert "нет доступа" not in gateway.sent_messages[-1][1]
    await service.handle_dev_seed_data(7777, 7777)
    assert "только администратору" in gateway.sent_messages[-1][1]
    assert not settings.can_switch_cabinets(7777)


async def test_public_start_with_no_teaching_workspace_can_still_join_a_group():
    session = make_session()
    gateway = FakeTelegramGateway()
    settings = make_settings(public_teacher_registration_enabled=True, telegram_bot_token="123:test")
    service = TelegramCommandService(session, gateway, settings)
    await service.confirm_group_creation(1001, 1001, "Speaking B1", [])
    group = session.query(LearningProfile).filter_by(name="Speaking B1").one()
    payload = build_group_invite_link(settings, group).split("?start=")[1]

    assert await service.handle_start(7777, 7777)
    assert await service.handle_start(7777, 7777, payload, display_name="Мария")
    assert await service.handle_start(7777, 7777)
    assert gateway.webapp_buttons[-1][3].endswith("/student/cards")
    await service.handle_connect_zoom(7777, 7777)
    assert gateway.webapp_buttons[-1][3].endswith("/student/cards")
    assert [member.student.telegram_user_id for member in group.memberships] == [7777]

    assert await service.handle_start(8888, 8888)
    await service.confirm_group_creation(8888, 8888, "Own group", [])
    assert not await service.handle_start(8888, 8888, payload, display_name="Преподаватель")


async def test_start_with_student_invite_links_student_telegram_account():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(session=session, gateway=gateway, settings=make_settings())
    teacher = User(telegram_user_id=1001, role="teacher", is_active=True)
    session.add(teacher)
    session.flush()
    student = Student(
        teacher_user_id=teacher.id,
        name="Анна",
        invite_token_hash=hash_invite_token("invite-token"),
        invite_status="active",
    )
    session.add(student)
    session.commit()

    await service.handle_start(
        telegram_user_id=222333444,
        chat_id=222333444,
        start_payload="student_invite-token",
    )

    session.refresh(student)
    assert student.telegram_user_id == 222333444
    assert student.invite_status == "used"
    assert gateway.sent_messages == []
    assert gateway.webapp_buttons == [
        (
            222333444,
            (
                "Готово ✅\n"
                "Вы подключены как ученик: Анна.\n\n"
                "Нажмите кнопку ниже, чтобы открыть карточки после уроков."
            ),
            "Открыть карточки",
            "https://englishtutorai.ru/student/cards",
        )
    ]


async def test_start_for_linked_student_returns_cards_webapp_button():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(session=session, gateway=gateway, settings=make_settings())
    teacher = User(telegram_user_id=1001, role="teacher", is_active=True)
    session.add(teacher)
    session.flush()
    session.add(
        Student(
            teacher_user_id=teacher.id,
            name="Анна",
            telegram_user_id=222333444,
            invite_status="used",
        )
    )
    session.commit()

    await service.handle_start(telegram_user_id=222333444, chat_id=222333444)

    assert gateway.sent_messages == []
    assert gateway.webapp_buttons == [
        (
            222333444,
            (
                "Готово ✅\n"
                "Вы подключены как ученик: Анна.\n\n"
                "Нажмите кнопку ниже, чтобы открыть карточки после уроков."
            ),
            "Открыть карточки",
            "https://englishtutorai.ru/student/cards",
        )
    ]


async def test_start_with_invalid_student_invite_returns_error_without_linking():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(session=session, gateway=gateway, settings=make_settings())

    await service.handle_start(telegram_user_id=222333444, chat_id=222333444, start_payload="student_missing")

    assert gateway.sent_messages == [
        (
            222333444,
            "Ссылка недействительна или устарела. Попросите преподавателя отправить новую ссылку.",
        )
    ]


async def test_start_rejects_non_allowed_teacher_without_creating_user():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(session=session, gateway=gateway, settings=make_settings())

    await service.handle_start(telegram_user_id=7777, chat_id=777)

    assert session.query(User).count() == 0
    assert gateway.sent_messages == [
        (
            777,
            "У вас нет доступа к этому боту.\n\n"
            "Ваш Telegram ID: 7777\n"
            "Передайте этот ID администратору для подключения.",
        )
    ]


async def test_zoom_review_mode_allows_reviewer_start_and_teacher_webapp_button():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(
        session=session,
        gateway=gateway,
        settings=make_settings(zoom_review_access_enabled=True),
    )

    await service.handle_start(telegram_user_id=7777, chat_id=777)
    await service.handle_cards(telegram_user_id=7777, chat_id=777)

    reviewer = session.query(User).filter_by(telegram_user_id=7777).one()
    assert reviewer.role == "teacher"
    assert gateway.sent_messages == [(777, START_NOTICE_TEXT), (777, START_CONNECT_TEXT)]
    assert gateway.webapp_buttons == [
        (
            777,
            CARD_REVIEW_WEBAPP_TEXT,
            "Открыть кабинет",
            "https://englishtutorai.ru/teacher/cards",
        )
    ]


async def test_zoom_review_mode_allows_reviewer_to_get_oauth_url():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(
        session=session,
        gateway=gateway,
        settings=make_settings(zoom_review_access_enabled=True),
    )

    await service.handle_connect_zoom(telegram_user_id=7777, chat_id=777)

    reviewer = session.query(User).filter_by(telegram_user_id=7777).one()
    assert reviewer.role == "teacher"
    assert len(gateway.sent_messages) == 1
    chat_id, message = gateway.sent_messages[0]
    assert chat_id == 777
    assert message.startswith("Подключите Zoom по ссылке:\nhttps://zoom.us/oauth/authorize?")
    assert "client_id=zoom-client-id" in message
    assert "state=" in message


async def test_connect_zoom_alias_accepts_reviewer_connect_zoom_text_in_review_mode():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(
        session=session,
        gateway=gateway,
        settings=make_settings(zoom_review_access_enabled=True),
    )

    await service.handle_connect_alias(telegram_user_id=7777, chat_id=777, command_args="Zoom")

    assert len(gateway.sent_messages) == 1
    assert gateway.sent_messages[0][0] == 777
    assert gateway.sent_messages[0][1].startswith("Подключите Zoom по ссылке:\nhttps://zoom.us/oauth/authorize?")


async def test_connect_alias_rejects_unknown_target_without_creating_reviewer():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(
        session=session,
        gateway=gateway,
        settings=make_settings(zoom_review_access_enabled=True),
    )

    await service.handle_connect_alias(telegram_user_id=7777, chat_id=777, command_args="calendar")

    assert session.query(User).count() == 0
    assert gateway.sent_messages == [(777, "Чтобы подключить Zoom, отправьте /connect_zoom или /connect Zoom.")]


async def test_dev_seed_data_admin_command_recreates_test_profile_lessons_and_cards():
    session = make_session()
    gateway = FakeTelegramGateway()
    image_client = FakeSeedImageClient()
    service = TelegramCommandService(
        session=session,
        gateway=gateway,
        settings=make_settings(telegram_admin_id=956230172, openverse_images_enabled=True),
        image_client=image_client,
    )

    await service.handle_dev_seed_data(telegram_user_id=956230172, chat_id=956230172)
    await service.handle_dev_seed_data(telegram_user_id=956230172, chat_id=956230172)

    teacher = session.query(User).filter_by(telegram_user_id=956230172).one()
    student = session.query(Student).filter_by(telegram_user_id=956230172, teacher_user_id=teacher.id).one()
    profile = session.query(LearningProfile).filter_by(teacher_user_id=teacher.id, name="Тест Мария").one()
    lessons = session.query(Lesson).filter_by(teacher_user_id=teacher.id, learning_profile_id=profile.id).all()
    cards = session.query(VocabularyCard).filter_by(teacher_user_id=teacher.id, learning_profile_id=profile.id).all()

    assert student.name == "Тест Мария"
    assert student.invite_status == "used"
    assert len(profile.memberships) == 1
    assert len(lessons) == 2
    assert session.query(LessonAnalysis).join(Lesson).filter(Lesson.learning_profile_id == profile.id).count() == 2
    homework = session.query(StudentHomework).filter_by(student_id=student.id, slot="current").one()
    assert homework.lesson_date_label == "После урока 10 августа"
    assert homework.summary_text == "Сегодня говорили о путешествиях и практиковали Past Simple."
    assert homework.homework_items == [
        "Exercise 4, page 32",
        "5–7 предложений про последнюю поездку",
        "повторить 8 новых слов",
    ]
    assert homework.new_cards_count == 4
    assert sorted(card.status for card in cards) == ["draft", "draft", "published", "published"]
    assert all(card.image_url and card.image_source_url for card in cards)
    assert all(card.image_creator == "Seed photographer" for card in cards)
    assert all(card.image_license == "by" for card in cards)
    assert sorted(image_client.queries) == sorted(["journey", "improve", "fluency", "make progress"] * 2)
    assert gateway.sent_messages[-1] == (
        956230172,
        "Тестовые данные готовы ✅\n\n"
        "Профиль: Тест Мария\n"
        "Уроков: 2\n"
        "Draft-карточек: 2\n"
        "Published-карточек: 2\n\n"
        "Откройте /cards для преподавательского WebApp или /start для ученического WebApp.",
    )


async def test_dev_seed_data_is_admin_only():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(
        session=session,
        gateway=gateway,
        settings=make_settings(telegram_admin_id=956230172),
    )

    await service.handle_dev_seed_data(telegram_user_id=1001, chat_id=555)

    assert session.query(LearningProfile).count() == 0
    assert gateway.sent_messages == [(555, "Эта команда доступна только администратору.")]


async def test_dev_seed_data_is_available_to_zoom_reviewer_in_review_mode():
    session = make_session()
    gateway = FakeTelegramGateway()
    image_client = FakeSeedImageClient()
    service = TelegramCommandService(
        session=session,
        gateway=gateway,
        settings=make_settings(
            telegram_admin_id=956230172,
            zoom_review_access_enabled=True,
            openverse_images_enabled=True,
        ),
        image_client=image_client,
    )

    await service.handle_dev_seed_data(telegram_user_id=7777, chat_id=777)

    teacher = session.query(User).filter_by(telegram_user_id=7777).one()
    profile = session.query(LearningProfile).filter_by(teacher_user_id=teacher.id, name="Тест Мария").one()
    cards = session.query(VocabularyCard).filter_by(teacher_user_id=teacher.id, learning_profile_id=profile.id).all()
    assert len(cards) == 4
    assert sorted(card.status for card in cards) == ["draft", "draft", "published", "published"]
    assert all(card.image_url and card.image_source_url for card in cards)
    assert sorted(image_client.queries) == ["fluency", "improve", "journey", "make progress"]
    assert gateway.sent_messages[-1][0] == 777
    assert "Тестовые данные готовы" in gateway.sent_messages[-1][1]


async def test_status_reports_zoom_connection_and_lesson_count():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(session=session, gateway=gateway, settings=make_settings())
    teacher = User(telegram_user_id=1001, role="teacher", is_active=True)
    session.add(teacher)
    session.flush()
    session.add(
        Lesson(
            teacher_user_id=teacher.id,
            meeting_id="1",
            meeting_uuid="uuid-1",
            processing_status="completed",
        )
    )
    session.commit()

    await service.handle_status(telegram_user_id=1001, chat_id=555)

    assert gateway.sent_messages == [
        (
            555,
            "Статус бота\n" "Пользователь: активен\n" "Zoom: не подключён\n" "Обработано уроков: 1",
        )
    ]


async def test_last_report_returns_latest_teacher_analysis():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(session=session, gateway=gateway, settings=make_settings())
    teacher = User(telegram_user_id=1001, role="teacher", is_active=True)
    session.add(teacher)
    session.flush()
    first_lesson = Lesson(
        teacher_user_id=teacher.id,
        meeting_id="1",
        meeting_uuid="uuid-1",
        processing_status="completed",
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    second_lesson = Lesson(
        teacher_user_id=teacher.id,
        meeting_id="2",
        meeting_uuid="uuid-2",
        processing_status="completed",
        created_at=datetime(2026, 1, 2, tzinfo=UTC),
    )
    session.add_all([first_lesson, second_lesson])
    session.flush()
    session.add_all(
        [
            LessonAnalysis(
                lesson_id=first_lesson.id,
                analysis_json={"summary": "old"},
                teacher_report="Old report",
                student_message="Old student message",
                model="gpt-4.1-mini",
                prompt_version="v1",
            ),
            LessonAnalysis(
                lesson_id=second_lesson.id,
                analysis_json={"summary": "new"},
                teacher_report="New report",
                student_message="New student message",
                model="gpt-4.1-mini",
                prompt_version="v1",
            ),
        ]
    )
    session.commit()

    await service.handle_last_report(telegram_user_id=1001, chat_id=555)

    assert gateway.sent_messages == [
        (
            555,
            "Последний отчёт\n\nNew report",
        )
    ]


async def test_admin_last_report_returns_latest_analysis_across_teachers():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(session=session, gateway=gateway, settings=make_settings())
    teacher = User(telegram_user_id=1001, role="teacher", is_active=True)
    session.add(teacher)
    session.flush()
    lesson = Lesson(
        teacher_user_id=teacher.id,
        meeting_id="3",
        meeting_uuid="uuid-3",
        processing_status="completed",
    )
    session.add(lesson)
    session.flush()
    session.add(
        LessonAnalysis(
            lesson_id=lesson.id,
            analysis_json={"summary": "admin"},
            teacher_report="Admin visible report",
            student_message="Admin visible student message",
            model="gpt-4.1-mini",
            prompt_version="v1",
        )
    )
    session.commit()

    await service.handle_last_report(telegram_user_id=9001, chat_id=9001)

    assert gateway.sent_messages == [
        (
            9001,
            "Последний отчёт\n\nAdmin visible report",
        )
    ]


async def test_admin_last_error_returns_latest_processing_error():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(session=session, gateway=gateway, settings=make_settings())
    teacher = User(telegram_user_id=1001, role="teacher", is_active=True)
    session.add(teacher)
    session.flush()
    session.add(
        Lesson(
            teacher_user_id=teacher.id,
            meeting_id="2",
            meeting_uuid="uuid-2",
            processing_status="failed",
            processing_error="Zoom transcript download failed",
        )
    )
    session.commit()

    await service.handle_last_error(telegram_user_id=9001, chat_id=9001)

    assert gateway.sent_messages == [(9001, "Последняя ошибка\nZoom transcript download failed")]


async def test_add_student_creates_individual_profile_and_invite_link():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(session=session, gateway=gateway, settings=make_settings())

    await service.handle_add_student(telegram_user_id=1001, chat_id=555, student_name="Анна")

    student = session.query(Student).filter_by(name="Анна").one()
    profile = session.query(LearningProfile).filter_by(name="Анна").one()
    assert profile.profile_type == "individual"
    assert profile.memberships[0].student_id == student.id
    assert student.invite_token_hash is not None
    assert "Ссылка для ученика Анна:" in gateway.sent_messages[0][1]
    assert "https://t.me/EnglishTutorHelperAIBot?start=student_" in gateway.sent_messages[0][1]
    assert student.invite_token_hash not in gateway.sent_messages[0][1]


async def test_add_group_creates_group_profile_members_and_invite_links():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(session=session, gateway=gateway, settings=make_settings())

    await service.handle_add_group(
        telegram_user_id=1001,
        chat_id=555,
        group_spec="Speaking B1: Мария, Катя, Мария",
    )

    profile = session.query(LearningProfile).filter_by(name="Speaking B1").one()
    assert profile.profile_type == "group"
    assert sorted(member.student.name for member in profile.memberships) == ["Катя", "Мария"]
    message = gateway.sent_messages[0][1]
    assert "Группа создана ✅" in message
    assert "Speaking B1" in message
    assert "Мария: https://t.me/EnglishTutorHelperAIBot?start=student_" in message
    assert "Катя: https://t.me/EnglishTutorHelperAIBot?start=student_" in message


async def test_add_group_returns_help_for_invalid_format():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(session=session, gateway=gateway, settings=make_settings())

    await service.handle_add_group(telegram_user_id=1001, chat_id=555, group_spec="Speaking B1")

    assert gateway.sent_messages == [
        (
            555,
            "Создадим группу для общих уроков.\n\n"
            "Сначала отправьте название группы.\n"
            "Например: Speaking B1",
        )
    ]


async def test_add_group_without_args_starts_step_by_step_flow():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(session=session, gateway=gateway, settings=make_settings())

    await service.handle_add_group(telegram_user_id=1001, chat_id=555)

    assert gateway.sent_messages == [
        (
            555,
            "Создадим группу для общих уроков.\n\n"
            "Сначала отправьте название группы.\n"
            "Например: Speaking B1",
        )
    ]


async def test_group_creation_preview_uses_inline_confirmation_buttons():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(session=session, gateway=gateway, settings=make_settings())

    await service.handle_group_members_preview(
        chat_id=555,
        group_name="Speaking B1",
        raw_member_names="Анна, Мария, Анна",
    )

    assert gateway.inline_buttons == [
        (
            555,
            "Проверьте группу:\n\n"
            "Группа: Speaking B1\n"
            "Ученики:\n"
            "- Анна\n"
            "- Мария\n\n"
            "Создать группу?",
            [("Да, создать", "group_create_confirm"), ("Изменить", "group_create_change")],
        )
    ]


async def test_group_creation_confirm_creates_group_from_collected_steps():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(session=session, gateway=gateway, settings=make_settings())

    await service.confirm_group_creation(
        telegram_user_id=1001,
        chat_id=555,
        group_name="Speaking B1",
        member_names=["Анна", "Мария"],
    )

    profile = session.query(LearningProfile).filter_by(name="Speaking B1").one()
    assert profile.profile_type == "group"
    assert sorted(member.student.name for member in profile.memberships) == ["Анна", "Мария"]
    message = gateway.sent_messages[0][1]
    assert "Группа создана ✅" in message
    assert "Ученики:" in message
    assert "- Анна" in message
    assert "- Мария" in message
    assert "Следующий шаг" in message
    assert "/add_zoom_meeting ссылка | Speaking B1" in message


async def test_group_invite_joins_two_accounts_and_is_safe_to_reopen():
    session = make_session()
    gateway = FakeTelegramGateway()
    settings = make_settings(telegram_bot_token="123:test")
    service = TelegramCommandService(session, gateway, settings)

    await service.confirm_group_creation(1001, 1001, "Speaking B1", ["Анна"])
    profile = session.query(LearningProfile).filter_by(name="Speaking B1").one()
    link = build_group_invite_link(settings, profile)
    assert link is not None
    assert link in gateway.sent_messages[0][1]
    assert gateway.sent_messages[0][1].count("https://t.me/") == 1
    payload = link.split("?start=")[1]
    assert len(payload) <= 64

    assert not await service.handle_start(1001, 1001, payload, display_name="Преподаватель")
    assert await service.handle_start(303, 303, payload, display_name="Анна")
    assert await service.handle_start(404, 404, payload, display_name="Мария")
    assert await service.handle_start(303, 303, payload, display_name="Анна")
    assert [(member.student.name, member.student.telegram_user_id) for member in profile.memberships] == [
        ("Анна", None), ("Анна (2)", 303), ("Мария", 404),
    ]
    assert [button[0] for button in gateway.webapp_buttons] == [303, 404, 303]
    assert all(button[3].endswith("/student/cards") for button in gateway.webapp_buttons)


async def test_owner_can_join_another_teachers_group_without_losing_the_teacher_start():
    session = make_session()
    gateway = FakeTelegramGateway()
    settings = make_settings(
        telegram_bot_token="123:test", telegram_admin_id=1002, allowed_telegram_teacher_ids="1001,1002,1003",
    )
    service = TelegramCommandService(session, gateway, settings)
    await service.confirm_group_creation(1001, 1001, "Speaking B1", [])
    await service.confirm_group_creation(1002, 1002, "Группа владельца", [])
    other_group = session.query(LearningProfile).filter_by(name="Speaking B1").one()
    own_group = session.query(LearningProfile).filter_by(name="Группа владельца").one()
    other_invite = build_group_invite_link(settings, other_group).split("?start=")[1]
    own_invite = build_group_invite_link(settings, own_group).split("?start=")[1]

    assert not await service.handle_start(1002, 1002, own_invite, display_name="Мария")
    assert not await service.handle_start(1003, 1003, other_invite, display_name="Другой преподаватель")
    assert await service.handle_start(1002, 1002, other_invite, display_name="Мария")
    assert await service.handle_start(1002, 1002, other_invite, display_name="Мария")
    assert [member.student.telegram_user_id for member in other_group.memberships] == [1002]
    assert gateway.webapp_buttons[-1][3].endswith("/student/cards")

    assert await service.handle_start(1002, 1002)
    assert gateway.sent_messages[-2] == (1002, START_NOTICE_TEXT)
    assert gateway.markups[-1].inline_keyboard[-1][0].web_app.url.endswith("/teacher/cards")


async def test_rotated_group_invite_stops_working_and_other_teacher_link_stays_private():
    session = make_session()
    settings = make_settings(telegram_bot_token="123:test")
    service = TelegramCommandService(session, FakeTelegramGateway(), settings)
    await service.confirm_group_creation(1001, 1001, "Speaking B1", [])
    profile = session.query(LearningProfile).filter_by(name="Speaking B1").one()
    old_link = build_group_invite_link(settings, profile)
    assert old_link is not None
    profile.group_invite_nonce = generate_invite_token()
    other_teacher = User(telegram_user_id=1002, role="teacher", is_active=True)
    session.add(other_teacher)
    session.flush()
    session.add(Student(name="Мария", teacher_user_id=other_teacher.id, telegram_user_id=404))
    session.commit()
    new_link = build_group_invite_link(settings, profile)
    assert new_link is not None

    assert not await service.handle_start(303, 303, old_link.split("?start=")[1], display_name="Анна")
    assert not await service.handle_start(404, 404, new_link.split("?start=")[1], display_name="Мария")
    assert not profile.memberships
    assert await service.handle_start(303, 303, new_link.split("?start=")[1], display_name="Анна")
    assert [member.student.telegram_user_id for member in profile.memberships] == [303]


async def test_demo_lesson_command_sends_one_example_without_creating_lesson_data():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(session=session, gateway=gateway, settings=make_settings())

    await service.handle_demo_lesson(telegram_user_id=1001, chat_id=555)

    [(chat_id, message, button, url)] = gateway.webapp_buttons
    assert chat_id == 555
    assert message.startswith("<b>Демо-отчёт по уроку</b>\n<i>09.12.2026 в 15:00 МСК</i>")
    assert "<b>Разбор ошибок</b>" in message
    assert "Where you went? → <b>Where did you go?</b>" in message
    assert "<i>Для тренировки</i> — Where did you stay?" in message
    assert gateway.webapp_parse_modes == ["HTML"]
    assert button == "Проверить урок"
    assert url == "https://englishtutorai.ru/teacher/demo"
    assert not gateway.sent_messages
    assert session.query(User).count() == 0
    assert session.query(Lesson).count() == 0
    assert session.query(Student).count() == 0


async def test_cards_command_returns_teacher_webapp_button():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(session=session, gateway=gateway, settings=make_settings())

    await service.handle_cards(telegram_user_id=1001, chat_id=555)

    assert gateway.sent_messages == []
    assert gateway.webapp_buttons == [
        (
            555,
            CARD_REVIEW_WEBAPP_TEXT,
            "Открыть кабинет",
            "https://englishtutorai.ru/teacher/cards",
        )
    ]


async def test_connect_zoom_returns_oauth_authorization_url():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(session=session, gateway=gateway, settings=make_settings())

    await service.handle_connect_zoom(telegram_user_id=1001, chat_id=555)

    assert len(gateway.sent_messages) == 1
    chat_id, message = gateway.sent_messages[0]
    assert chat_id == 555
    assert message.startswith("Подключите Zoom по ссылке:\nhttps://zoom.us/oauth/authorize?")
    assert "client_id=zoom-client-id" in message
    assert "state=" in message
    assert "с выключенным VPN" in message


async def test_disconnect_zoom_removes_teacher_zoom_tokens():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(session=session, gateway=gateway, settings=make_settings())
    teacher = User(telegram_user_id=1001, role="teacher", is_active=True)
    session.add(teacher)
    session.flush()
    session.add(
        ZoomToken(
            user_id=teacher.id,
            zoom_account_id="zoom-account-1",
            zoom_user_id="zoom-user-1",
            access_token="access",
            refresh_token="refresh",
            expires_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
    )
    session.commit()

    await service.handle_disconnect_zoom(telegram_user_id=1001, chat_id=555)

    assert session.query(ZoomToken).filter_by(user_id=teacher.id).count() == 0
    assert gateway.sent_messages == [(555, "Zoom отключён.")]


async def test_add_zoom_meeting_subscribes_teacher_to_meeting_link():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(session=session, gateway=gateway, settings=make_settings())

    await service.handle_add_zoom_meeting(
        telegram_user_id=1001,
        chat_id=555,
        meeting_link="https://us06web.zoom.us/j/987654321?pwd=secret",
    )

    user = session.query(User).filter_by(telegram_user_id=1001).one()
    subscription = session.query(ZoomMeetingSubscription).filter_by(user_id=user.id).one()
    assert subscription.meeting_id == "987654321"
    assert subscription.meeting_url == "https://us06web.zoom.us/j/987654321?pwd=secret"
    assert subscription.learning_profile_id is None
    assert subscription.is_active is True
    assert gateway.sent_messages == [
        (
            555,
            "Готово ✅\n"
            "Я буду анализировать данные только по Zoom-конференции 987654321.\n\n"
            "Важно: данные появятся только если подключённый Zoom-аккаунт имеет доступ "
            "к данным этой конференции. Обычно для этого нужен платный Zoom-тариф с "
            "облачной записью и автоматической расшифровкой.",
        )
    ]
    assert "хост" not in gateway.sent_messages[0][1].lower()


async def test_add_zoom_meeting_can_link_to_learning_profile_by_name():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(session=session, gateway=gateway, settings=make_settings())
    await service.handle_add_group(
        telegram_user_id=1001,
        chat_id=555,
        group_spec="Speaking B1: Мария, Катя",
    )
    gateway.sent_messages.clear()

    await service.handle_add_zoom_meeting(
        telegram_user_id=1001,
        chat_id=555,
        meeting_link="https://us06web.zoom.us/j/777888999 | Speaking B1",
    )

    user = session.query(User).filter_by(telegram_user_id=1001).one()
    profile = session.query(LearningProfile).filter_by(teacher_user_id=user.id, name="Speaking B1").one()
    subscription = session.query(ZoomMeetingSubscription).filter_by(user_id=user.id, meeting_id="777888999").one()
    assert subscription.learning_profile_id == profile.id
    assert subscription.meeting_url == "https://us06web.zoom.us/j/777888999"
    assert "Профиль: Speaking B1" in gateway.sent_messages[0][1]


async def test_add_zoom_meeting_creates_default_profile_in_zoom_review_mode():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(
        session=session,
        gateway=gateway,
        settings=make_settings(zoom_review_access_enabled=True),
    )

    await service.handle_add_zoom_meeting(
        telegram_user_id=7777,
        chat_id=555,
        meeting_link="https://us06web.zoom.us/j/777888999",
    )

    user = session.query(User).filter_by(telegram_user_id=7777).one()
    profile = session.query(LearningProfile).filter_by(teacher_user_id=user.id, name="Test Student").one()
    subscription = session.query(ZoomMeetingSubscription).filter_by(user_id=user.id, meeting_id="777888999").one()
    assert subscription.learning_profile_id == profile.id
    assert "Профиль: Test Student" in gateway.sent_messages[0][1]


async def test_add_zoom_meeting_returns_help_for_unknown_learning_profile():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(session=session, gateway=gateway, settings=make_settings())

    await service.handle_add_zoom_meeting(
        telegram_user_id=1001,
        chat_id=555,
        meeting_link="https://us06web.zoom.us/j/777888999 | Missing Profile",
    )

    assert session.query(ZoomMeetingSubscription).count() == 0
    assert gateway.sent_messages == [(555, "Учебный профиль не найден: Missing Profile")]


async def test_add_zoom_meeting_rejects_invalid_link():
    session = make_session()
    gateway = FakeTelegramGateway()
    service = TelegramCommandService(session=session, gateway=gateway, settings=make_settings())

    await service.handle_add_zoom_meeting(telegram_user_id=1001, chat_id=555, meeting_link="not-a-zoom-link")

    assert session.query(ZoomMeetingSubscription).count() == 0
    assert "Пришлите ссылку Zoom" in gateway.sent_messages[0][1]


