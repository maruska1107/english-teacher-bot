from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.base import Base
from app.main import create_app
from app.models import (
    LearningProfile,
    LearningProfileMember,
    Lesson,
    LessonAnalysis,
    ProcessedWebhookEvent,
    Student,
    StudentCardProgress,
    User,
    VocabularyCard,
    ZoomMeetingSubscription,
    ZoomToken,
)


def test_settings_build_database_url_from_parts_when_not_explicit():
    settings = Settings(
        app_env="test",
        postgres_user="teacher",
        postgres_password="secret",
        postgres_host="db",
        postgres_port=5432,
        postgres_db="english_teacher_bot",
        telegram_bot_token="token",
        allowed_telegram_teacher_ids="1001, 1002",
        telegram_admin_id=999,
        zoom_client_id="zoom-client",
        zoom_client_secret="zoom-secret",
        zoom_redirect_uri="https://example.com/api/zoom/oauth/callback",
        zoom_webhook_secret_token="webhook-secret",
        openai_api_key="openai-key",
    )

    assert str(settings.database_url) == ("postgresql+psycopg://teacher:secret@db:5432/english_teacher_bot")
    assert settings.allowed_teacher_ids == [1001, 1002]


def test_health_endpoint_returns_static_status_without_database():
    app = create_app()
    client = TestClient(app)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "english-teacher-bot"}


def test_zoom_landing_page_explains_oauth_flow():
    app = create_app()
    client = TestClient(app)

    root_response = client.get("/")
    assert root_response.status_code == 200
    assert "ZOOM_verify_c5df37580d2446f59658896a833eec7a" in root_response.text

    root_head_response = client.head("/")
    assert root_head_response.status_code == 200

    response = client.get("/zoom")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "English Tutor AI" in response.text
    assert "Open Telegram Bot" in response.text
    assert "https://t.me/EnglishTutorHelperAIBot" in response.text
    assert "ZOOM_verify_c5df37580d2446f59658896a833eec7a" in response.text
    assert "does not store video recordings" in response.text
    assert "/connect_zoom" in response.text

    head_response = client.head("/zoom")

    assert head_response.status_code == 200
    assert head_response.headers["content-type"].startswith("text/html")


def test_teacher_cards_webapp_page_is_available():
    app = create_app()
    client = TestClient(app)

    response = client.get("/teacher/cards")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "Telegram.WebApp" in response.text
    assert "x-telegram-init-data" in response.text
    assert "/api/teacher/cards" in response.text
    assert "/api/teacher/card-profiles" in response.text
    assert "Новые карточки" in response.text
    assert "Опубликованные" in response.text
    assert "+ Добавить слово" in response.text
    assert "Опубликовать все карточки" in response.text
    assert "Удалить" in response.text
    assert 'data-student-tab="cards"' in response.text
    assert 'data-student-tab="homework"' in response.text
    assert "/api/teacher/homework?profile_id=" in response.text
    assert 'data-profile-type="group">Создать группу' in response.text
    assert 'data-profile-type="individual">Добавить ученика' in response.text
    assert 'data-action="show-add-form"' in response.text
    assert 'type="button"' in response.text
    assert "event.preventDefault()" in response.text
    assert response.text.index('id="profile-cards"') < response.text.index("${addWordHtml}")
    assert response.text.index("${addWordHtml}") < response.text.index('<div class="actions">${publishButton}</div>')
    assert "draftCards.push(createdCard)" in response.text
    assert "Слово / фраза *" in response.text
    assert "Перевод *" in response.text
    assert "Пример (необязательно)" in response.text
    assert "updateCreateCardButton" in response.text
    assert 'data-action="create-card" disabled' in response.text
    assert 'name="new_definition_en"' not in response.text
    assert 'name="new_source_phrase"' not in response.text
    assert 'name="new_level"' not in response.text
    assert 'detailEl.addEventListener("input"' in response.text
    assert "updateCreateCardButton();" in response.text
    assert "border: 1px solid" in response.text
    assert "button:disabled" in response.text
    assert "archive" not in response.text
    assert ".badge-new" in response.text
    assert ".badge-muted" in response.text
    assert "input:focus, textarea:focus" in response.text
    assert "Заменить картинку" in response.text
    assert "Убрать картинку" in response.text
    assert "Показать ещё" in response.text
    assert "Фото:" in response.text
    assert "imageOptionsState = new Map()" in response.text
    assert "safeHttpsUrl" in response.text
    assert "option.image_id" in response.text
    assert 'JSON.stringify({ image_id: option.image_id })' in response.text
    assert "replaceDraftCard" in response.text
    assert "syncDraftEditsFromDom" in response.text
    assert "escapeHtml(card.image_creator)" in response.text
    assert "escapeHtml(option.creator)" in response.text
    assert 'data-action="image-fallback"' not in response.text
    assert ".card-thumbnail" in response.text
    published_template = response.text.split("function publishedCardTemplate", maxsplit=1)[1].split(
        "function addWordPanel", maxsplit=1
    )[0]
    assert "${cardImageTemplate(card)}" in published_template

    head_response = client.head("/teacher/cards")
    assert head_response.status_code == 200


def test_teacher_demo_webapp_is_separate_from_the_authenticated_cabinet():
    client = TestClient(create_app())
    demo = client.get("/teacher/demo")
    assert demo.status_code == 200
    assert "<body data-lesson-demo>" in demo.text
    assert 'id="demo-lesson-data"' in demo.text
    assert "Демо · Speaking B1" in demo.text
    assert "Написать два вопроса с did" in demo.text

    regular = client.get("/teacher/cards")
    assert "<body data-lesson-demo>" not in regular.text
    assert 'id="demo-lesson-data"' not in regular.text
    assert client.get("/api/teacher/lesson-reviews/1").status_code == 401


def test_student_cards_webapp_page_is_available():
    app = create_app()
    client = TestClient(app)

    response = client.get("/student/cards")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "Telegram.WebApp" in response.text
    assert "x-telegram-init-data" in response.text
    assert "/api/student/cards" in response.text
    assert "Карточки" in response.text
    assert "Статистика" in response.text
    assert 'data-section="cards"' in response.text
    assert 'data-section="stats"' in response.text
    assert 'data-section="unlearned"' not in response.text
    assert 'data-section="all"' not in response.text
    assert "Обучение" not in response.text
    assert "Все карточки" not in response.text
    assert "Повторяйте слова после уроков" not in response.text
    assert "К изучению" not in response.text
    assert "Показать перевод" in response.text
    assert "studyCards" in response.text
    assert 'card.status !== "known"' in response.text
    assert "flipCard" in response.text
    assert "Не знаю" not in response.text
    assert "Ещё учу" in response.text
    assert "Знаю" in response.text
    assert response.text.count('data-study-progress="learning"') == 1
    assert response.text.count('data-study-progress="known"') == 1
    assert "TutorHelper" in response.text
    assert 'class="cabinet-header"' in response.text
    assert "data:image/webp;base64," in response.text
    assert "bottom-nav" in response.text
    assert 'data-section="home"' in response.text
    assert 'id="appearance"' in response.text
    assert 'id="dashboard"' in response.text
    assert "data-show-translation" in response.text
    assert ".flashcard-with-image" in response.text
    assert ".flashcard-answer" in response.text
    assert ".flashcard-image" in response.text
    assert "width: 100%" in response.text
    assert "height: var(--flashcard-image-height)" in response.text
    assert "object-fit: cover" in response.text
    assert "loading=\"lazy\"" in response.text
    assert "referrerpolicy=\"no-referrer\"" in response.text
    assert "handleImageError(img)" in response.text
    assert "flashcard-image-failed" in response.text
    assert "flashcard-image-placeholder" in response.text
    assert "Изображение недоступно" in response.text
    assert "imageBlock(card)" in response.text
    assert "const image = imageBlock(card);" in response.text
    assert response.text.count("${image}") == 1
    assert "attributionHtml(card)" in response.text
    assert "Атрибуция недоступна." in response.text
    assert 'href="${escapeHtml(sourceUrl)}"' in response.text
    assert 'href="${escapeHtml(licenseUrl)}"' in response.text
    assert '<span class="flashcard-image-source">источник</span>' not in response.text
    assert "safeHttpsUrl" in response.text
    assert 'class="flashcard-image-source"' in response.text
    assert 'class="flashcard-image-license"' in response.text
    assert "card?.image_source_url" in response.text
    assert "card?.image_license_url" in response.text
    assert "grid-template-rows: var(--flashcard-image-height) auto" in response.text
    assert "overflow-wrap: anywhere" in response.text
    assert "white-space: normal" in response.text
    assert 'role="button" tabindex="0"' in response.text
    assert 'aria-pressed="${isFlipped}"' in response.text
    assert "handleFlashcardActivation(event, flipCard)" in response.text
    assert "card.image_search_query" not in response.text
    assert "api.openverse.org" not in response.text
    assert ".flashcard-main" in response.text
    assert "overflow-wrap: anywhere" in response.text
    assert ".study-actions" in response.text
    assert '<div class="actions study-actions">${actions}</div>' in response.text
    assert "#faf7fa" in response.text
    assert "#501844" in response.text
    assert "#f2e8fa" in response.text
    assert "#eaf5c2" in response.text
    assert "var(--tg-theme-" not in response.text
    assert "Новых слов <strong>${newCount}</strong>" in response.text
    assert 'data-card-mode="study"' in response.text
    assert 'data-card-mode="list"' in response.text
    assert "Учить" in response.text
    assert "Список" in response.text
    assert "renderCardList" in response.text
    assert "listFilter" in response.text
    assert 'data-list-filter="learning"' in response.text
    assert 'data-list-filter="known"' in response.text
    assert "card-mode-tab-active" in response.text
    assert "filter-chip-active" in response.text
    assert "filter-switch" in response.text
    assert ".list-card .actions" in response.text
    assert "justify-content: flex-end" in response.text
    assert "#dbeafe" not in response.text
    assert "Повторять" in response.text
    assert "Новое" not in response.text
    assert "statusLabel" not in response.text
    assert '<span class="badge">${statusLabel(card.status)}</span>' not in response.text
    assert "Слов: ${cards.length}" in response.text
    assert '<div class="study-progress">Слов: ${cards.length}</div>' in response.text
    assert "setStatus(`Слов:" not in response.text
    assert "Новые от преподавателя" not in response.text
    assert "Уже в изучении" not in response.text
    assert "Учить эти слова" not in response.text
    assert "renderUnlearned" not in response.text
    assert "renderStats" in response.text
    assert "Словарный запас" in response.text
    assert "knownPercent" in response.text
    assert "Осталось учить" in response.text
    body_before_study = response.text.split("</style>", maxsplit=1)[1].split('<section id="study"', maxsplit=1)[0]
    assert "summary-grid" not in body_before_study

    head_response = client.head("/student/cards")
    assert head_response.status_code == 200


def test_marketplace_required_pages_are_available():
    app = create_app()
    client = TestClient(app)

    expected_pages = {
        "/privacy": ["Privacy Policy", "data subject rights", "Zoom OAuth", "video recordings"],
        "/terms": ["Terms of Use", "English Tutor AI", "Zoom", "Telegram"],
        "/support": [
            "Support",
            "support@englishtutorai.ru",
            "EnglishTutorHelperAIBot",
            "Telegram",
            "Support channels",
            "What to include",
            "First response SLA",
            "within 2 business days",
            "Zoom connection",
            "meeting link",
        ],
        "/documentation": [
            "Zoom App Documentation",
            "Adding English Tutor AI",
            "Requirements before using Zoom features",
            "Using the App",
            "Connect Zoom",
            "Add a Zoom meeting",
            "Review vocabulary cards",
            "Student flashcard practice",
            "Troubleshooting",
            "Removing the App",
            "Requesting data deletion",
            "/connect_zoom",
            "/disconnect_zoom",
        ],
    }

    for path, expected_texts in expected_pages.items():
        response = client.get(path)

        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/html")
        for expected_text in expected_texts:
            assert expected_text in response.text

        head_response = client.head(path)
        assert head_response.status_code == 200


def test_database_schema_supports_learning_profiles_and_cards():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        teacher = User(telegram_user_id=956230172, role="teacher", is_active=True)
        session.add(teacher)
        session.flush()

        student = Student(
            teacher_user_id=teacher.id,
            name="Анна",
            telegram_user_id=111222333,
            invite_token_hash="hashed-token",
            invite_status="active",
        )
        profile = LearningProfile(
            teacher_user_id=teacher.id,
            name="Анна",
            profile_type="individual",
            card_publish_mode="manual_review",
        )
        session.add_all([student, profile])
        session.flush()

        membership = LearningProfileMember(
            learning_profile_id=profile.id,
            student_id=student.id,
        )
        subscription = ZoomMeetingSubscription(
            user_id=teacher.id,
            learning_profile_id=profile.id,
            meeting_id="987654321",
            meeting_url="https://example.zoom.us/j/987654321",
            is_active=True,
        )
        lesson = Lesson(
            teacher_user_id=teacher.id,
            learning_profile_id=profile.id,
            meeting_id="987654321",
            meeting_uuid="meeting-uuid-learning-profile",
            processing_status="completed",
        )
        session.add_all([membership, subscription, lesson])
        session.flush()

        card = VocabularyCard(
            teacher_user_id=teacher.id,
            learning_profile_id=profile.id,
            lesson_id=lesson.id,
            term="make progress",
            translation_ru="делать успехи",
            definition_en="to improve",
            example_sentence="She made progress with pronunciation.",
            source_phrase="make progress",
            level="A2",
            status="draft",
        )
        session.add(card)
        session.flush()

        progress = StudentCardProgress(
            student_id=student.id,
            card_id=card.id,
            status="new",
            review_count=0,
        )
        session.add(progress)
        session.commit()

        saved_profile = session.get(LearningProfile, profile.id)
        assert saved_profile.teacher.telegram_user_id == 956230172
        assert saved_profile.memberships[0].student.name == "Анна"
        assert saved_profile.zoom_meeting_subscriptions[0].meeting_id == "987654321"
        assert saved_profile.lessons[0].meeting_uuid == "meeting-uuid-learning-profile"
        assert saved_profile.vocabulary_cards[0].term == "make progress"
        assert saved_profile.vocabulary_cards[0].student_progress[0].student.name == "Анна"


def test_database_schema_supports_required_user_owned_entities():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        user = User(telegram_user_id=123456789, role="teacher", is_active=True)
        session.add(user)
        session.flush()

        token = ZoomToken(
            user_id=user.id,
            zoom_account_id="account-1",
            zoom_user_id="zoom-user-1",
            access_token="encrypted-access-token",
            refresh_token="encrypted-refresh-token",
            expires_at=datetime.now(UTC),
        )
        lesson = Lesson(
            teacher_user_id=user.id,
            meeting_id="987654321",
            meeting_uuid="meeting-uuid",
            transcript="WEBVTT\n\n00:00:00.000 --> 00:00:03.000\nHello!",
            processing_status="pending",
        )
        session.add_all([token, lesson])
        session.flush()

        analysis = LessonAnalysis(
            lesson_id=lesson.id,
            analysis_json={"summary": "Short summary"},
            teacher_report="Teacher report",
            student_message="Student message",
            model="gpt-4.1-mini",
            prompt_version="v1",
        )
        event = ProcessedWebhookEvent(
            event_id="event-1",
            event_type="recording.transcript_completed",
            status="processed",
        )
        session.add_all([analysis, event])
        session.commit()

        saved_lesson = session.get(Lesson, lesson.id)
        assert saved_lesson.teacher.telegram_user_id == 123456789
        assert saved_lesson.analysis.teacher_report == "Teacher report"
        assert session.query(ZoomToken).filter_by(user_id=user.id).one().zoom_user_id == "zoom-user-1"
        assert session.query(ProcessedWebhookEvent).filter_by(event_id="event-1").one().status == "processed"
