import hashlib
import hmac
import json
from urllib.parse import quote

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from telegram import InlineKeyboardMarkup

from app.api.teacher_lesson_reviews import get_telegram_notifier
from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db_session
from app.main import create_app
from app.models import (
    LearningProfile,
    LearningProfileMember,
    Lesson,
    LessonAnalysis,
    Student,
    StudentHomework,
    User,
    VocabularyCard,
)


def make_session() -> Session:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    return session_factory()


def make_settings() -> Settings:
    return Settings(app_env="test", telegram_bot_token="test-bot-token", allowed_telegram_teacher_ids="1001,2002")


class FakeTelegramNotifier:
    def __init__(self) -> None:
        self.messages: list[tuple[int, str, InlineKeyboardMarkup | None]] = []
        self.edits: list[tuple[int, int, str, InlineKeyboardMarkup]] = []
        self.blocked: set[int] = set()

    async def send_message(
        self, chat_id: int, text: str, reply_markup: InlineKeyboardMarkup | None = None
    ) -> int:
        if chat_id in self.blocked:
            raise RuntimeError("Cannot reach chat")
        self.messages.append((chat_id, text, reply_markup))
        return 100 + len(self.messages)

    async def edit_message(
        self, chat_id: int, message_id: int, text: str, reply_markup: InlineKeyboardMarkup,
    ) -> bool:
        if chat_id in self.blocked:
            raise RuntimeError("Cannot reach chat")
        self.edits.append((chat_id, message_id, text, reply_markup))
        return True


def signed_init_data(telegram_user_id: int, bot_token: str = "test-bot-token") -> str:
    fields = {
        "auth_date": "1780000000",
        "query_id": "teacher-reviews-test",
        "user": json.dumps({"id": telegram_user_id, "first_name": "Teacher"}, separators=(",", ":")),
    }
    data_check_string = "\n".join(f"{key}={fields[key]}" for key in sorted(fields))
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    signature = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    return "&".join(f"{key}={quote(value)}" for key, value in {**fields, "hash": signature}.items())


def make_client(session: Session, notifier: FakeTelegramNotifier | None = None) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_settings] = make_settings

    def override_db_session():
        yield session

    app.dependency_overrides[get_db_session] = override_db_session
    app.dependency_overrides[get_telegram_notifier] = lambda: notifier or FakeTelegramNotifier()
    return TestClient(app)


def seed_review_lesson(session: Session) -> tuple[User, Student, LearningProfile, Lesson]:
    teacher = User(telegram_user_id=1001, role="teacher", is_active=True)
    other_teacher = User(telegram_user_id=2002, role="teacher", is_active=True)
    session.add_all([teacher, other_teacher])
    session.flush()
    student = Student(teacher_user_id=teacher.id, name="Аня", telegram_user_id=3003, invite_status="used")
    profile = LearningProfile(teacher_user_id=teacher.id, name="Аня", profile_type="individual")
    session.add_all([student, profile])
    session.flush()
    session.add(LearningProfileMember(learning_profile_id=profile.id, student_id=student.id))
    lesson = Lesson(
        teacher_user_id=teacher.id,
        learning_profile_id=profile.id,
        meeting_id="lesson-1",
        meeting_uuid="lesson-review-1",
        processing_status="completed",
    )
    session.add(lesson)
    session.flush()
    session.add(
        LessonAnalysis(
            lesson_id=lesson.id,
            analysis_json={
                "summary": "Сегодня говорили о путешествиях и Past Simple.",
                "strengths": ["Ты стала давать более длинные ответы."],
                "mistakes": [
                    {
                        "quote": "We was in Italy.",
                        "correction": "We were in Italy.",
                        "explanation": "После we используем were.",
                    }
                ],
                "homework": ["Exercise 4, page 32", "повторить 8 новых слов"],
                "vocabulary_cards": [],
            },
            teacher_report="Отчёт по уроку\n\nДомашнее задание:\n- Exercise 4, page 32",
            student_message="✨ Аня, итоги сегодняшнего урока готовы",
            model="test",
            prompt_version="test-v1",
        )
    )
    session.add(
        VocabularyCard(
            teacher_user_id=teacher.id,
            learning_profile_id=profile.id,
            lesson_id=lesson.id,
            term="journey",
            translation_ru="путешествие",
            status="draft",
        )
    )
    session.add(
        VocabularyCard(
            teacher_user_id=teacher.id,
            learning_profile_id=profile.id,
            lesson_id=lesson.id,
            term="fluency",
            translation_ru="беглость речи",
            status="draft",
        )
    )
    session.commit()
    return teacher, student, profile, lesson


def test_teacher_can_list_pending_lesson_reviews():
    session = make_session()
    _, _, _, lesson = seed_review_lesson(session)
    client = make_client(session)

    response = client.get("/api/teacher/lesson-reviews", headers={"x-telegram-init-data": signed_init_data(1001)})

    assert response.status_code == 200
    assert response.json() == {
        "reviews": [
            {
                "lesson_id": lesson.id,
                "student_name": "Аня",
                "lesson_date_label": "После урока",
                "summary_text": "Сегодня говорили о путешествиях и Past Simple.",
                "homework_items": ["Exercise 4, page 32", "повторить 8 новых слов"],
                "new_cards_count": 2,
                "profile_id": lesson.learning_profile_id,
                "cards": [
                    {
                        "id": lesson.vocabulary_cards[1].id,
                        "learning_profile_id": lesson.learning_profile_id,
                        "term": "fluency",
                        "translation_ru": "беглость речи",
                        "definition_en": None,
                        "example_sentence": None,
                        "source_phrase": None,
                        "level": None,
                        "status": "draft",
                        "image_url": None,
                        "image_source_url": None,
                        "image_creator": None,
                        "image_license": None,
                        "image_license_url": None,
                        "image_search_query": None,
                    },
                    {
                        "id": lesson.vocabulary_cards[0].id,
                        "learning_profile_id": lesson.learning_profile_id,
                        "term": "journey",
                        "translation_ru": "путешествие",
                        "definition_en": None,
                        "example_sentence": None,
                        "source_phrase": None,
                        "level": None,
                        "status": "draft",
                        "image_url": None,
                        "image_source_url": None,
                        "image_creator": None,
                        "image_license": None,
                        "image_license_url": None,
                        "image_search_query": None,
                    },
                ],
            }
        ]
    }


def test_teacher_confirm_publishes_homework_and_removes_pending_review():
    session = make_session()
    _, student, _, lesson = seed_review_lesson(session)
    client = make_client(session)

    response = client.post(
        f"/api/teacher/lesson-reviews/{lesson.id}/confirm",
        headers={"x-telegram-init-data": signed_init_data(1001)},
    )

    assert response.status_code == 200
    assert response.json()["slot"] == "current"
    homework = (
        session.query(StudentHomework)
        .filter_by(student_id=student.id, lesson_id=lesson.id, slot="current")
        .one()
    )
    assert homework.summary_text == "Сегодня говорили о путешествиях и Past Simple."
    assert homework.wins_text == "Ты стала давать более длинные ответы."
    assert "We was in Italy." in homework.focus_text
    assert homework.homework_items == ["Exercise 4, page 32", "повторить 8 новых слов"]
    assert homework.new_cards_count == 2
    assert {card.status for card in lesson.vocabulary_cards} == {"published"}

    pending = client.get("/api/teacher/lesson-reviews", headers={"x-telegram-init-data": signed_init_data(1001)})
    assert pending.json() == {"reviews": []}


def test_teacher_confirm_notifies_connected_students_with_homework_and_cards_link():
    session = make_session()
    _, student, _, lesson = seed_review_lesson(session)
    notifier = FakeTelegramNotifier()
    client = make_client(session, notifier=notifier)

    response = client.post(
        f"/api/teacher/lesson-reviews/{lesson.id}/confirm",
        headers={"x-telegram-init-data": signed_init_data(1001)},
    )

    assert response.status_code == 200
    [(chat_id, text, markup)] = notifier.messages
    assert chat_id == student.telegram_user_id
    assert text == "✨ Итоги урока готовы\n\n📝 Домашка добавлена\n🧠 Новые карточки: 2"
    assert markup is not None
    [(cabinet_button,)] = markup.inline_keyboard
    assert cabinet_button.text == "Открыть ДЗ и карточки"
    assert cabinet_button.web_app.url == f"https://englishtutorai.ru/student/cards?lesson={lesson.id}"


def test_edvibe_link_can_be_cleared_and_survives_older_draft_requests():
    session = make_session()
    _, _, _, lesson = seed_review_lesson(session)
    client = make_client(session)
    headers = {"x-telegram-init-data": signed_init_data(1001)}
    base = f"/api/teacher/lesson-reviews/{lesson.id}"
    payload = {"summary_text": "", "wins_text": "", "focus_text": "", "homework_items": []}
    url = "https://edvibe.example/lessons/4?share=group%2F9#exercise"

    assert client.get(base, headers=headers).json()["edvibe_url"] is None
    for invalid_url in ("javascript:alert(1)", "http://edvibe.example/", "https://user:pass@edvibe.example/"):
        rejected = client.patch(f"{base}/draft", headers=headers, json={**payload, "edvibe_url": invalid_url})
        assert rejected.status_code == 422
    saved = client.patch(f"{base}/draft", headers=headers, json={**payload, "edvibe_url": f" {url} "})
    assert saved.status_code == 200
    assert saved.json()["edvibe_url"] == url

    old_client = client.patch(f"{base}/draft", headers=headers, json=payload)
    assert old_client.json()["edvibe_url"] == url
    cleared = client.patch(f"{base}/draft", headers=headers, json={**payload, "edvibe_url": ""})
    assert cleared.status_code == 200
    assert cleared.json()["edvibe_url"] is None


def test_group_preview_saves_edits_and_publishes_to_all_members():
    session = make_session()
    teacher, first_student, profile, lesson = seed_review_lesson(session)
    profile.name = "Speaking B1"
    profile.profile_type = "group"
    second_student = Student(teacher_user_id=teacher.id, name="Катя")
    session.add(second_student)
    session.flush()
    session.add(LearningProfileMember(learning_profile_id=profile.id, student_id=second_student.id))
    session.commit()
    notifier = FakeTelegramNotifier()
    client = make_client(session, notifier=notifier)
    headers = {"x-telegram-init-data": signed_init_data(1001)}
    base = f"/api/teacher/lesson-reviews/{lesson.id}"
    detail = client.get(base, headers=headers).json()
    assert detail["profile_name"] == "Speaking B1"
    history_url = "/api/teacher/lesson-reviews/history"
    row = client.get(history_url, headers=headers).json()["lessons"][0]
    assert row["title"] == detail["title"] != ""
    assert [(row["name"], row["telegram_connected"]) for row in detail["recipients"]] == [
        ("Аня", True), ("Катя", False),
    ]
    url = "https://edvibe.example/lessons/4?share=group%2F9#exercise"
    edits = {
        "summary_text": "Говорили о поездках", "wins_text": "Хорошие вопросы", "focus_text": "Past Simple",
        "homework_items": ["Новые задания"], "edvibe_url": url,
        "cards": [{"id": detail["cards"][0]["id"], "term": "trip"}],
    }
    updated = client.patch(f"{base}/draft", headers=headers, json=edits)
    assert updated.status_code == 200
    assert client.get(base, headers=headers).json()["cards"][0]["term"] == "trip"
    assert client.get(history_url, headers=headers).json()["lessons"][0]["title"] == edits["summary_text"]
    published = client.post(f"{base}/confirm", headers=headers)
    assert published.status_code == 200
    assert published.json()["unlinked_count"] == 1
    assert published.json()["notification_failures"] == 0
    assert published.json()["homework_items"] == ["Новые задания"]
    [(chat_id, _, markup)] = notifier.messages
    assert chat_id == first_student.telegram_user_id
    assert markup is not None
    [(cabinet_button,), (edvibe_button,)] = markup.inline_keyboard
    assert cabinet_button.web_app.url == f"https://englishtutorai.ru/student/cards?lesson={lesson.id}"
    assert edvibe_button.text == "Открыть задание в Edvibe"
    assert edvibe_button.url == url
    assert edvibe_button.web_app is None
    assert {row.edvibe_url for row in session.query(StudentHomework).all()} == {url}
    assert {tuple(row.homework_items) for row in session.query(StudentHomework).all()} == {("Новые задания",)}
    assert [row.lesson_id for row in session.query(StudentHomework).all()] == [lesson.id, lesson.id]
    student_headers = {"x-telegram-init-data": signed_init_data(3003)}
    student_homework = client.get("/api/student/homework", headers=student_headers).json()["items"][0]
    assert student_homework["lesson_id"] == lesson.id
    assert student_homework["summary_text"] == edits["summary_text"]
    assert student_homework["wins_text"] == edits["wins_text"]
    assert student_homework["focus_text"] == edits["focus_text"]
    assert student_homework["homework_items"] == edits["homework_items"]
    assert student_homework["edvibe_url"] == url
    published_cards = client.get("/api/student/cards", headers=student_headers).json()["cards"]
    assert len(published_cards) == 2
    assert {card["lesson_id"] for card in published_cards} == {lesson.id}


def test_published_edvibe_correction_updates_existing_chat_message_and_all_student_snapshots():
    session = make_session()
    teacher, student, profile, lesson = seed_review_lesson(session)
    profile.profile_type = "group"
    classmate = Student(teacher_user_id=teacher.id, name="Катя")
    session.add(classmate)
    session.flush()
    session.add(LearningProfileMember(learning_profile_id=profile.id, student_id=classmate.id))
    session.commit()
    notifier = FakeTelegramNotifier()
    client = make_client(session, notifier=notifier)
    headers = {"x-telegram-init-data": signed_init_data(1001)}
    student_headers = {"x-telegram-init-data": signed_init_data(3003)}
    base = f"/api/teacher/lesson-reviews/{lesson.id}"
    correction = f"{base}/edvibe"
    first_url = "https://edvibe.example/first"
    final_url = "https://edvibe.example/final?assignment=3"
    draft = {"summary_text": "Итоги", "wins_text": "", "focus_text": "", "homework_items": [], "edvibe_url": first_url}

    assert client.patch(correction, headers=headers, json={"edvibe_url": final_url}).status_code == 409
    assert client.patch(f"{base}/draft", headers=headers, json=draft).status_code == 200
    published = client.post(f"{base}/confirm", headers=headers)
    assert published.status_code == 200
    assert [row["delivery_status"] for row in published.json()["recipients"]] == ["sent", "unlinked"]
    assert client.patch(correction, headers=headers, json={"edvibe_url": "http://example.org"}).status_code == 422
    assert client.patch(
        correction, headers={"x-telegram-init-data": signed_init_data(2002)}, json={"edvibe_url": final_url},
    ).status_code == 404

    updated = client.patch(correction, headers=headers, json={"edvibe_url": final_url})
    assert updated.status_code == 200
    assert updated.json()["edvibe_url"] == final_url
    assert {row.edvibe_url for row in session.query(StudentHomework).all()} == {final_url}
    assert client.get(f"/api/student/homework/{lesson.id}", headers=student_headers).json()["edvibe_url"] == final_url
    assert len(notifier.messages) == 1
    [(chat_id, message_id, text, markup)] = notifier.edits
    assert (chat_id, message_id) == (student.telegram_user_id, 101)
    assert "Домашка добавлена" in text
    assert markup.inline_keyboard[1][0].url == final_url
    assert client.patch(correction, headers=headers, json={"edvibe_url": final_url}).status_code == 200
    assert len(notifier.edits) == 1

    removed = client.patch(correction, headers=headers, json={"edvibe_url": None})
    assert removed.status_code == 200
    assert removed.json()["edvibe_url"] is None
    _, _, text, markup = notifier.edits[-1]
    assert "Домашка добавлена" not in text
    assert "Новые карточки: 2" in text
    [(button,)] = markup.inline_keyboard
    assert button.text == "Открыть итоги и карточки"

    # Notifications sent before tracking was introduced cannot be edited in place.
    saved = session.query(StudentHomework).filter_by(student_id=student.id).one()
    saved.telegram_chat_id = saved.telegram_message_id = saved.telegram_delivery_status = None
    session.commit()
    assert client.get(base, headers=headers).json()["recipients"][0]["delivery_status"] == "unknown"
    assert client.patch(correction, headers=headers, json={"edvibe_url": final_url}).status_code == 200
    assert len(notifier.messages) == 2
    assert "Материалы урока обновлены" in notifier.messages[-1][1]
    assert notifier.messages[-1][2].inline_keyboard[1][0].url == final_url


def test_failed_notification_can_be_retried_without_republishing_or_sending_twice():
    session = make_session()
    _, student, _, lesson = seed_review_lesson(session)
    notifier = FakeTelegramNotifier()
    notifier.blocked.add(student.telegram_user_id)
    client = make_client(session, notifier=notifier)
    headers = {"x-telegram-init-data": signed_init_data(1001)}
    base = f"/api/teacher/lesson-reviews/{lesson.id}"
    published = client.post(f"{base}/confirm", headers=headers)
    assert published.status_code == 200
    assert published.json()["notification_failures"] == 1
    assert client.get(base, headers=headers).json()["recipients"][0]["delivery_status"] == "failed"

    notifier.blocked.clear()
    url = f"{base}/notifications/{student.id}/retry"
    assert client.post(url, headers=headers).json()["delivery_status"] == "sent"
    assert client.post(url, headers=headers).json()["delivery_status"] == "sent"
    assert client.get(base, headers=headers).json()["recipients"][0]["delivery_status"] == "sent"
    assert len(notifier.messages) == 1
    assert not notifier.edits
    assert session.query(StudentHomework).count() == 1


def test_results_only_notification_omits_homework_and_cards():
    session = make_session()
    _, _, _, lesson = seed_review_lesson(session)
    session.query(VocabularyCard).filter_by(lesson_id=lesson.id).delete()
    session.commit()
    notifier = FakeTelegramNotifier()
    client = make_client(session, notifier=notifier)
    headers = {"x-telegram-init-data": signed_init_data(1001)}
    base = f"/api/teacher/lesson-reviews/{lesson.id}"
    draft = {"summary_text": "Итоги", "wins_text": "", "focus_text": "", "homework_items": []}
    assert client.patch(f"{base}/draft", headers=headers, json=draft).status_code == 200
    assert client.post(f"{base}/confirm", headers=headers).status_code == 200
    [(_, text, markup)] = notifier.messages
    assert text == "✨ Итоги урока готовы"
    assert markup is not None
    [(button,)] = markup.inline_keyboard
    assert button.text == "Открыть итоги урока"


def test_published_lesson_stays_out_of_queue_after_its_homework_rotates_out():
    session = make_session()
    teacher, _, profile, first = seed_review_lesson(session)
    client = make_client(session)
    headers = {"x-telegram-init-data": signed_init_data(1001)}
    lessons = [first]
    for number in (2, 3, 4):
        lesson = Lesson(teacher_user_id=teacher.id, learning_profile_id=profile.id, meeting_id=str(number),
                        meeting_uuid=f"lesson-{number}", processing_status="completed")
        lesson.analysis = LessonAnalysis(analysis_json={"homework": [f"Задание {number}"]}, teacher_report="Отчёт",
                                        student_message="Итоги", model="test", prompt_version="test")
        session.add(lesson)
        lessons.append(lesson)
    session.commit()
    url = "https://edvibe.example/first-homework?class=b1"
    updated = client.patch(
        f"/api/teacher/lesson-reviews/{first.id}/draft", headers=headers,
        json={
            "summary_text": "Первый урок", "wins_text": "", "focus_text": "", "homework_items": ["Первое задание"],
            "edvibe_url": url,
        },
    )
    assert updated.status_code == 200
    for lesson in lessons:
        assert client.post(f"/api/teacher/lesson-reviews/{lesson.id}/confirm", headers=headers).status_code == 200

    student_headers = {"x-telegram-init-data": signed_init_data(3003)}
    page = client.get("/api/student/homework/history?limit=2", headers=student_headers).json()
    assert [item["lesson_id"] for item in page["items"]] == [lesson.id for lesson in reversed(lessons[-2:])]
    assert [item["slot"] for item in page["items"]] == ["current", "previous"]
    assert page["next_before_id"] is not None
    archived_page = client.get(
        f"/api/student/homework/history?before_id={page['next_before_id']}", headers=student_headers,
    ).json()
    assert archived_page["next_before_id"] is None
    assert [item["lesson_id"] for item in archived_page["items"]] == [lessons[1].id, first.id]
    assert {item["slot"] for item in archived_page["items"]} == {"archived"}
    archived = archived_page["items"][-1]
    assert archived["lesson_id"] == first.id
    assert archived["homework_items"] == ["Первое задание"]
    assert archived["edvibe_url"] == url
    detail = client.get(f"/api/student/homework/{first.id}", headers=student_headers)
    assert detail.status_code == 200
    assert detail.json() == archived

    late_student = Student(teacher_user_id=teacher.id, name="Маша", telegram_user_id=3004, invite_status="used")
    session.add(late_student)
    session.flush()
    session.add(LearningProfileMember(learning_profile_id=profile.id, student_id=late_student.id))
    session.commit()
    late_headers = {"x-telegram-init-data": signed_init_data(3004)}
    assert client.get(f"/api/student/homework/{first.id}", headers=late_headers).status_code == 404
    assert client.get("/api/student/homework/history", headers=late_headers).json()["items"] == []

    assert client.get("/api/teacher/lesson-reviews", headers=headers).json()["reviews"] == []
    history = client.get(
        f"/api/teacher/lesson-reviews/history?profile_id={profile.id}", headers=headers,
    ).json()["lessons"]
    assert {row["status"] for row in history} == {"sent"}
    assert client.post(f"/api/teacher/lesson-reviews/{first.id}/confirm", headers=headers).status_code == 409


def test_profile_settings_bind_zoom_and_reissue_unlinked_student_invitation():
    session = make_session()
    teacher, student, profile, _ = seed_review_lesson(session)
    student.telegram_user_id = None
    session.commit()
    client = make_client(session)
    headers = {"x-telegram-init-data": signed_init_data(teacher.telegram_user_id)}
    base = f"/api/teacher/card-profiles/{profile.id}"
    attached = client.put(f"{base}/zoom", headers=headers, json={"meeting_url": "https://us06web.zoom.us/j/123456789"})
    assert attached.status_code == 200
    assert attached.json()["zoom_meeting_ids"] == ["123456789"]
    assert not attached.json()["students"][0]["telegram_connected"]
    invite_path = f"{base}/students/{student.id}/invite"
    first = client.post(invite_path, headers=headers)
    second = client.post(invite_path, headers=headers)
    assert first.status_code == second.status_code == 200
    assert first.json()["invite_link"] != second.json()["invite_link"]
    other_headers = {"x-telegram-init-data": signed_init_data(2002)}
    assert client.get(f"{base}/settings", headers=other_headers).status_code == 404
    assert client.post(invite_path, headers=other_headers).status_code == 404
    detached = client.delete(f"{base}/zoom/123456789", headers=headers)
    assert detached.json()["zoom_meeting_ids"] == []


def test_teacher_can_edit_and_delete_review_draft_cards_before_confirm():
    session = make_session()
    _, _, _, lesson = seed_review_lesson(session)
    client = make_client(session)
    journey_card, fluency_card = sorted(lesson.vocabulary_cards, key=lambda card: card.term)

    updated = client.patch(
        f"/api/teacher/lesson-reviews/cards/{journey_card.id}",
        headers={"x-telegram-init-data": signed_init_data(1001)},
        json={"term": "journey updated", "translation_ru": "поездка", "example_sentence": "A long journey."},
    )
    deleted = client.delete(
        f"/api/teacher/lesson-reviews/cards/{fluency_card.id}",
        headers={"x-telegram-init-data": signed_init_data(1001)},
    )
    confirmed = client.post(
        f"/api/teacher/lesson-reviews/{lesson.id}/confirm",
        headers={"x-telegram-init-data": signed_init_data(1001)},
    )

    assert updated.status_code == 200
    assert updated.json()["term"] == "journey updated"
    assert deleted.status_code == 204
    assert confirmed.status_code == 200
    cards = session.query(VocabularyCard).filter_by(lesson_id=lesson.id).all()
    assert [(card.term, card.status) for card in cards] == [("journey updated", "published")]


def test_teacher_review_confirm_publishes_only_cards_from_that_lesson():
    session = make_session()
    _, _, profile, lesson = seed_review_lesson(session)
    client = make_client(session)
    manual_card = VocabularyCard(
        teacher_user_id=lesson.teacher_user_id,
        learning_profile_id=profile.id,
        lesson_id=None,
        term="manual",
        translation_ru="ручная",
        status="draft",
    )
    session.add(manual_card)
    session.commit()

    response = client.post(
        f"/api/teacher/lesson-reviews/{lesson.id}/confirm",
        headers={"x-telegram-init-data": signed_init_data(1001)},
    )

    assert response.status_code == 200
    assert {card.status for card in lesson.vocabulary_cards} == {"published"}
    assert manual_card.status == "draft"


def test_teacher_cannot_edit_foreign_or_published_review_card():
    session = make_session()
    _, _, _, lesson = seed_review_lesson(session)
    client = make_client(session)
    card = lesson.vocabulary_cards[0]

    foreign = client.patch(
        f"/api/teacher/lesson-reviews/cards/{card.id}",
        headers={"x-telegram-init-data": signed_init_data(2002)},
        json={"term": "bad"},
    )
    card.status = "published"
    session.commit()
    published = client.delete(
        f"/api/teacher/lesson-reviews/cards/{card.id}",
        headers={"x-telegram-init-data": signed_init_data(1001)},
    )

    assert foreign.status_code == 404
    assert published.status_code == 404


def test_teacher_confirm_rejects_repeated_or_foreign_lesson():
    session = make_session()
    _, _, _, lesson = seed_review_lesson(session)
    client = make_client(session)

    foreign = client.post(
        f"/api/teacher/lesson-reviews/{lesson.id}/confirm",
        headers={"x-telegram-init-data": signed_init_data(2002)},
    )
    first = client.post(
        f"/api/teacher/lesson-reviews/{lesson.id}/confirm",
        headers={"x-telegram-init-data": signed_init_data(1001)},
    )
    repeated = client.post(
        f"/api/teacher/lesson-reviews/{lesson.id}/confirm",
        headers={"x-telegram-init-data": signed_init_data(1001)},
    )

    assert foreign.status_code == 404
    assert first.status_code == 200
    assert repeated.status_code == 409


def test_teacher_can_view_current_and_previous_homework_for_own_profile():
    session = make_session()
    _, student, profile, lesson = seed_review_lesson(session)
    client = make_client(session)
    session.add(
        StudentHomework(
            student_id=student.id,
            learning_profile_id=profile.id,
            lesson_id=lesson.id,
            slot="current",
            lesson_date_label="После урока",
            summary_text="Текущее ДЗ",
            wins_text="Сильная речь",
            focus_text="Past Simple",
            homework_items=["Exercise 4"],
            new_cards_count=2,
        )
    )
    session.add(
        StudentHomework(
            student_id=student.id,
            learning_profile_id=profile.id,
            lesson_id=None,
            slot="previous",
            lesson_date_label="Предыдущий урок",
            summary_text="Предыдущее ДЗ",
            wins_text="",
            focus_text="",
            homework_items=["Read page 12"],
            new_cards_count=1,
        )
    )
    session.commit()

    response = client.get(
        f"/api/teacher/homework?profile_id={profile.id}",
        headers={"x-telegram-init-data": signed_init_data(1001)},
    )
    foreign = client.get(
        f"/api/teacher/homework?profile_id={profile.id}",
        headers={"x-telegram-init-data": signed_init_data(2002)},
    )

    assert response.status_code == 200
    assert [item["slot"] for item in response.json()["items"]] == ["current", "previous"]
    assert response.json()["items"][0]["summary_text"] == "Текущее ДЗ"
    assert response.json()["items"][1]["homework_items"] == ["Read page 12"]
    assert foreign.status_code == 404
