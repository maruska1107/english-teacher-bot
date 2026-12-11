from typing import Protocol

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from telegram import InlineKeyboardMarkup, ReplyKeyboardMarkup

from app.core.config import Settings
from app.demo_lesson import demo_report_text
from app.models import LearningProfile, LearningProfileMember, Lesson, LessonAnalysis, Student, User, VocabularyCard
from app.repositories.learning_profiles import LearningProfileRepository
from app.repositories.lessons import LessonRepository
from app.repositories.student_homework import StudentHomeworkRepository
from app.repositories.students import StudentRepository
from app.repositories.users import UserRepository
from app.repositories.zoom_meeting_subscriptions import ZoomMeetingSubscriptionRepository
from app.repositories.zoom_tokens import ZoomTokenRepository
from app.services.openverse_images import (
    OpenverseImageClient,
    OpenverseImageClientProtocol,
    build_image_query,
    lookup_card_image,
    persist_card_image_result,
)
from app.telegram.invites import (
    build_group_invite_link,
    build_student_invite_link,
    generate_invite_token,
    group_invite_profile_id,
    hash_invite_token,
    matches_group_invite,
)
from app.telegram.keyboards import disconnect_confirmation, main_menu, welcome_actions, zoom_menu
from app.telegram.lesson_reports import send_lesson_report
from app.telegram.messages import (
    ACCESS_DENIED_TEMPLATE,
    ADMIN_ONLY_TEXT,
    CARD_REVIEW_WEBAPP_TEXT,
    HELP_TEXT,
    MEETING_PROMPT_TEXT,
    MENU_TEXT,
    NO_ERRORS_TEXT,
    NO_REPORTS_TEXT,
    START_CONNECT_TEXT,
    START_MEETING_TEXT,
    START_NOTICE_TEXT,
    STUDENT_CARDS_WEBAPP_TEXT,
    ZOOM_CONNECT_NOT_READY_TEXT,
    ZOOM_DISCONNECTED_TEXT,
    ZOOM_MEETING_SUBSCRIBED_TEMPLATE,
)
from app.telegram.webapp_links import STUDENT_WEBAPP_URL, TEACHER_DEMO_URL
from app.zoom.meeting_links import extract_zoom_meeting_id
from app.zoom.oauth import ZoomOAuthService


class TelegramGateway(Protocol):
    async def send_message(
        self,
        chat_id: int,
        text: str,
        reply_markup: InlineKeyboardMarkup | ReplyKeyboardMarkup | None = None,
        *,
        parse_mode: str | None = None,
    ) -> None: ...

    async def send_webapp_button(
        self, chat_id: int, text: str, button_text: str, webapp_url: str, *, parse_mode: str | None = None,
    ) -> None: ...

    async def send_inline_buttons(self, chat_id: int, text: str, buttons: list[tuple[str, str]]) -> None: ...


class TelegramCommandService:
    """Business logic for Telegram commands.

    The service is intentionally independent from python-telegram-bot Update objects
    so command behavior can be tested without network calls.
    """

    def __init__(
        self,
        session: Session,
        gateway: TelegramGateway,
        settings: Settings,
        image_client: OpenverseImageClientProtocol | None = None,
    ) -> None:
        self.session = session
        self.gateway = gateway
        self.settings = settings
        self.image_client = image_client
        self.users = UserRepository(session)
        self.students = StudentRepository(session)
        self.learning_profiles = LearningProfileRepository(session)
        self.lessons = LessonRepository(session)
        self.zoom_meeting_subscriptions = ZoomMeetingSubscriptionRepository(session)
        self.zoom_tokens = ZoomTokenRepository(session)

    async def handle_start(
        self, telegram_user_id: int, chat_id: int, start_payload: str = "", *, display_name: str = "",
    ) -> bool:
        if start_payload.startswith("group_"):
            return await self._handle_group_invite_start(telegram_user_id, chat_id, start_payload, display_name)
        if start_payload.startswith("student_"):
            return await self._handle_student_invite_start(
                telegram_user_id=telegram_user_id,
                chat_id=chat_id,
                raw_token=start_payload.removeprefix("student_"),
            )
        linked_student = self.students.get_by_telegram_user_id(telegram_user_id)
        if linked_student is not None and not self.settings.can_switch_cabinets(telegram_user_id):
            await self._send_student_cards_button(chat_id, linked_student.name)
            return True
        teacher = self.users.get_by_telegram_id(telegram_user_id)
        can_register = (
            self.settings.public_teacher_registration_enabled
            and teacher is None
            and telegram_user_id == chat_id
        )
        if not (
            can_register or self.settings.zoom_review_access_enabled
            or self.users.has_teacher_access(telegram_user_id, teacher, self.settings)
        ):
            await self._send_access_denied(chat_id, telegram_user_id)
            return False

        user = self.users.get_or_create_teacher(telegram_user_id)
        self.session.commit()
        connected = self.lessons.has_zoom_connection(user.id)
        await self.gateway.send_message(chat_id, START_NOTICE_TEXT, reply_markup=main_menu())
        await self.gateway.send_message(
            chat_id,
            START_MEETING_TEXT if connected else START_CONNECT_TEXT,
            reply_markup=welcome_actions(connected),
        )
        return True

    async def handle_menu(self, telegram_user_id: int, chat_id: int) -> None:
        if await self._ensure_allowed_teacher(telegram_user_id, chat_id):
            await self.gateway.send_message(chat_id, MENU_TEXT, reply_markup=main_menu())

    async def handle_help(self, telegram_user_id: int, chat_id: int) -> None:
        if await self._ensure_allowed_teacher(telegram_user_id, chat_id):
            await self.gateway.send_message(chat_id, HELP_TEXT, reply_markup=main_menu())

    async def handle_my_zoom(self, telegram_user_id: int, chat_id: int) -> None:
        if not await self._ensure_allowed_teacher(telegram_user_id, chat_id):
            return
        user = self.users.get_by_telegram_id(telegram_user_id)
        assert user is not None
        connected = self.lessons.has_zoom_connection(user.id)
        count = self.lessons.count_completed_for_teacher(user.id)
        text = (
            "Мой Zoom ⚙️\n\n"
            f"Zoom: {'подключён ✅' if connected else 'не подключён'}\n"
            f"Обработано уроков: {count}\n\n"
        )
        text += (
            "Добавьте конференцию, чтобы получать отчёты по её урокам."
            if connected else "Подключите свой Zoom кнопкой ниже."
        )
        await self.gateway.send_message(chat_id, text, reply_markup=zoom_menu(connected))

    async def handle_prompt_meeting(self, telegram_user_id: int, chat_id: int) -> bool:
        if not await self._ensure_allowed_teacher(telegram_user_id, chat_id):
            return False
        await self.gateway.send_message(chat_id, MEETING_PROMPT_TEXT, reply_markup=main_menu())
        return True

    async def handle_ask_disconnect(self, telegram_user_id: int, chat_id: int) -> None:
        if not await self._ensure_allowed_teacher(telegram_user_id, chat_id):
            return
        await self.gateway.send_message(
            chat_id,
            "Отключить Zoom?\n\nДля обработки следующих уроков его потребуется подключить снова.",
            reply_markup=disconnect_confirmation(),
        )

    async def handle_connect_zoom(self, telegram_user_id: int, chat_id: int) -> None:
        if not await self._ensure_allowed_teacher_or_zoom_reviewer(telegram_user_id, chat_id):
            return
        user = self.users.get_by_telegram_id(telegram_user_id)
        assert user is not None
        try:
            authorization_url = ZoomOAuthService(
                session=self.session,
                settings=self.settings,
            ).build_authorization_url(user)
        except RuntimeError:
            await self.gateway.send_message(chat_id, ZOOM_CONNECT_NOT_READY_TEXT)
            return
        await self.gateway.send_message(
            chat_id,
            f"Подключите Zoom по ссылке:\n{authorization_url}\n\n"
            "Если Zoom покажет ошибку, скопируйте ссылку и откройте её в браузере с выключенным VPN.",
        )

    async def handle_connect_alias(self, telegram_user_id: int, chat_id: int, command_args: str = "") -> None:
        if command_args.strip().lower() != "zoom":
            await self.gateway.send_message(
                chat_id,
                "Чтобы подключить Zoom, отправьте /connect_zoom или /connect Zoom.",
            )
            return
        await self.handle_connect_zoom(telegram_user_id=telegram_user_id, chat_id=chat_id)

    async def handle_add_zoom_meeting(
        self, telegram_user_id: int, chat_id: int, meeting_link: str = "",
    ) -> bool | None:
        if not await self._ensure_allowed_teacher(telegram_user_id, chat_id):
            return None
        meeting_url, profile_name = self._parse_meeting_profile_spec(meeting_link)
        meeting_id = extract_zoom_meeting_id(meeting_url)
        if meeting_id is None:
            await self.gateway.send_message(
                chat_id,
                "Не получилось распознать ссылку.\n\n"
                "Пришлите ссылку Zoom ещё раз, например:\nhttps://us06web.zoom.us/j/123456789\n\n"
                "Или нажмите другую кнопку меню.",
                reply_markup=main_menu(),
            )
            return False
        user = self.users.get_by_telegram_id(telegram_user_id)
        assert user is not None
        learning_profile_id = None
        if profile_name is not None:
            profile = self.learning_profiles.get_by_teacher_and_name(user.id, profile_name)
            if profile is None:
                await self.gateway.send_message(chat_id, f"Учебный профиль не найден: {profile_name}")
                return False
            learning_profile_id = profile.id
        elif self.settings.zoom_review_access_enabled:
            profile = self._default_review_profile(user.id)
            learning_profile_id = profile.id
            profile_name = profile.name
        else:
            existing = self.zoom_meeting_subscriptions.active_for_user_and_meeting(user.id, meeting_id)
            if existing is not None:
                learning_profile_id = existing.learning_profile_id
        self.zoom_meeting_subscriptions.upsert_for_user(
            user_id=user.id,
            meeting_id=meeting_id,
            meeting_url=meeting_url.strip(),
            learning_profile_id=learning_profile_id,
        )
        self.session.commit()
        message = ZOOM_MEETING_SUBSCRIBED_TEMPLATE.format(meeting_id=meeting_id)
        if profile_name is not None:
            message = f"{message}\n\nПрофиль: {profile_name}"
        await self.gateway.send_message(chat_id, message)
        return True

    async def handle_add_student(self, telegram_user_id: int, chat_id: int, student_name: str = "") -> None:
        if not await self._ensure_allowed_teacher(telegram_user_id, chat_id):
            return
        normalized_name = student_name.strip()
        if not normalized_name:
            await self.gateway.send_message(chat_id, "Пришлите имя ученика в формате:\n/add_student Анна")
            return
        user = self.users.get_by_telegram_id(telegram_user_id)
        assert user is not None
        profile, student = self.learning_profiles.create_individual_profile(
            teacher_user_id=user.id,
            student_name=normalized_name,
        )
        invite_link = self._refresh_student_invite_link(student)
        self.session.commit()
        await self.gateway.send_message(
            chat_id,
            f"Ученик создан ✅\n\nСсылка для ученика {student.name}:\n{invite_link}",
        )

    async def handle_add_group(self, telegram_user_id: int, chat_id: int, group_spec: str = "") -> None:
        if not await self._ensure_allowed_teacher(telegram_user_id, chat_id):
            return
        group_name, member_names = self._parse_group_spec(group_spec)
        if group_name is None or not member_names:
            await self.prompt_group_name(chat_id)
            return
        await self.confirm_group_creation(
            telegram_user_id=telegram_user_id,
            chat_id=chat_id,
            group_name=group_name,
            member_names=member_names,
        )

    async def prompt_group_name(self, chat_id: int) -> None:
        await self.gateway.send_message(
            chat_id,
            "Создадим группу для общих уроков.\n\n"
            "Сначала отправьте название группы.\n"
            "Например: Speaking B1",
        )

    async def prompt_group_members(self, chat_id: int, group_name: str) -> None:
        await self.gateway.send_message(
            chat_id,
            f"Группа: {group_name.strip()}\n\n"
            "Теперь отправьте имена учеников через запятую.\n"
            "Например: Анна, Мария, Катя",
        )

    async def handle_group_members_preview(
        self,
        chat_id: int,
        group_name: str,
        raw_member_names: str,
    ) -> list[str] | None:
        member_names = self._parse_member_names(raw_member_names)
        if not group_name.strip() or not member_names:
            await self.prompt_group_members(chat_id=chat_id, group_name=group_name)
            return None
        member_lines = "\n".join(f"- {name}" for name in member_names)
        await self.gateway.send_inline_buttons(
            chat_id,
            "Проверьте группу:\n\n"
            f"Группа: {group_name.strip()}\n"
            "Ученики:\n"
            f"{member_lines}\n\n"
            "Создать группу?",
            [("Да, создать", "group_create_confirm"), ("Изменить", "group_create_change")],
        )
        return member_names

    async def confirm_group_creation(
        self,
        telegram_user_id: int,
        chat_id: int,
        group_name: str,
        member_names: list[str],
    ) -> None:
        if not await self._ensure_allowed_teacher(telegram_user_id, chat_id):
            return
        user = self.users.get_by_telegram_id(telegram_user_id)
        assert user is not None
        profile = self.learning_profiles.create_group_profile(
            teacher_user_id=user.id,
            profile_name=group_name.strip(),
            member_names=member_names,
        )
        profile.group_invite_nonce = generate_invite_token()
        shared_link = build_group_invite_link(self.settings, profile)
        members = sorted(profile.memberships, key=lambda member: member.student.name)
        member_lines = [f"- {member.student.name}" for member in members]
        if shared_link:
            invitation = f"Общая ссылка для группы:\n{shared_link}"
        else:
            invite_lines = [
                f"{member.student.name}: {self._refresh_student_invite_link(member.student)}" for member in members
            ]
            invitation = "Ссылки для учеников:\n" + "\n".join(invite_lines)
        self.session.commit()
        await self.gateway.send_message(
            chat_id,
            "Группа создана ✅\n\n"
            f"{profile.name}\n\n"
            "Ученики:\n"
            + "\n".join(member_lines)
            + f"\n\n{invitation}"
            + "\n\nСледующий шаг:\n"
            f"добавьте Zoom-ссылку для этой группы:\n/add_zoom_meeting ссылка | {profile.name}",
        )

    async def handle_demo_lesson(self, telegram_user_id: int, chat_id: int) -> None:
        if not await self._ensure_allowed_user_or_admin(telegram_user_id, chat_id):
            return
        await self.gateway.send_webapp_button(
            chat_id, demo_report_text(), "Проверить урок", TEACHER_DEMO_URL, parse_mode="HTML",
        )

    async def handle_cards(self, telegram_user_id: int, chat_id: int) -> None:
        if not await self._ensure_allowed_teacher(telegram_user_id, chat_id):
            return
        self.users.get_or_create_teacher(telegram_user_id)
        self.session.commit()
        await self.gateway.send_webapp_button(
            chat_id,
            CARD_REVIEW_WEBAPP_TEXT,
            "Открыть кабинет",
            "https://englishtutorai.ru/teacher/cards",
        )

    async def handle_disconnect_zoom(self, telegram_user_id: int, chat_id: int) -> None:
        if not await self._ensure_allowed_teacher(telegram_user_id, chat_id):
            return
        user = self.users.get_by_telegram_id(telegram_user_id)
        assert user is not None
        self.zoom_tokens.delete_for_user(user.id)
        self.session.commit()
        await self.gateway.send_message(chat_id, ZOOM_DISCONNECTED_TEXT)

    async def handle_dev_seed_data(self, telegram_user_id: int, chat_id: int) -> None:
        if telegram_user_id != self.settings.telegram_admin_id and not self.settings.zoom_review_access_enabled:
            await self.gateway.send_message(chat_id, ADMIN_ONLY_TEXT)
            return
        teacher = self.users.get_or_create_teacher(telegram_user_id)
        self.session.flush()
        profile_name = "Тест Мария"

        existing_profile = self.learning_profiles.get_by_teacher_and_name(teacher.id, profile_name)
        if existing_profile is not None:
            for lesson in list(existing_profile.lessons):
                self.session.delete(lesson)
            for card in list(existing_profile.vocabulary_cards):
                self.session.delete(card)
            for membership in list(existing_profile.memberships):
                self.session.delete(membership)
            self.session.delete(existing_profile)
            self.session.flush()

        existing_student = self.students.get_by_telegram_user_id(telegram_user_id)
        if existing_student is not None and existing_student.teacher_user_id != teacher.id:
            existing_student.telegram_user_id = None
            self.session.flush()
        student = self.students.get_by_teacher_and_name(teacher.id, profile_name)
        if student is None:
            student = Student(teacher_user_id=teacher.id, name=profile_name)
            self.session.add(student)
            self.session.flush()
        linked_student = self.students.get_by_telegram_user_id(telegram_user_id)
        if student.telegram_user_id not in {None, telegram_user_id} or (
            linked_student is not None and linked_student.id != student.id
        ):
            self.session.rollback()
            await self.gateway.send_message(
                chat_id, "Это приглашение не подходит для вашего Telegram. Уточните у преподавателя.",
            )
            return False
        student.telegram_user_id = telegram_user_id
        student.invite_status = "used"
        student.invite_token_hash = None

        profile = LearningProfile(
            teacher_user_id=teacher.id,
            name=profile_name,
            profile_type="individual",
            card_publish_mode="manual_review",
        )
        self.session.add(profile)
        self.session.flush()
        self.session.add(LearningProfileMember(learning_profile_id=profile.id, student_id=student.id))
        self.session.flush()

        lessons = []
        for index in range(1, 3):
            lesson = Lesson(
                teacher_user_id=teacher.id,
                learning_profile_id=profile.id,
                meeting_id=f"dev-meeting-{index}",
                meeting_uuid=f"dev-seed-{telegram_user_id}-{index}",
                processing_status="completed",
            )
            self.session.add(lesson)
            self.session.flush()
            self.session.add(
                LessonAnalysis(
                    lesson_id=lesson.id,
                    analysis_json={"summary": f"Тестовый урок {index}"},
                    teacher_report=f"Тестовый отчёт по уроку {index}.",
                    student_message=f"Сообщение ученику по тестовому уроку {index}.",
                    model="dev-seed",
                    prompt_version="dev-seed-v1",
                )
            )
            lessons.append(lesson)

        seed_cards = [
            ("journey", "путешествие", "published", lessons[0].id),
            ("improve", "улучшать", "published", lessons[0].id),
            ("fluency", "беглость речи", "draft", lessons[1].id),
            ("make progress", "делать успехи", "draft", lessons[1].id),
        ]
        saved_cards: list[VocabularyCard] = []
        for term, translation, card_status, lesson_id in seed_cards:
            card = VocabularyCard(
                teacher_user_id=teacher.id,
                learning_profile_id=profile.id,
                lesson_id=lesson_id,
                term=term,
                translation_ru=translation,
                example_sentence=f"Test example with {term}.",
                status=card_status,
            )
            self.session.add(card)
            saved_cards.append(card)

        image_queries = [(card, build_image_query(card)) for card in saved_cards]
        StudentHomeworkRepository(self.session).publish_current(
            student_id=student.id,
            learning_profile_id=profile.id,
            lesson_id=lessons[1].id,
            lesson_date_label="После урока 10 августа",
            summary_text="Сегодня говорили о путешествиях и практиковали Past Simple.",
            wins_text="Ты стала давать более длинные ответы и хорошо использовала новую лексику про путешествия.",
            focus_text=(
                "was / were\n"
                "❌ We was in Italy.\n"
                "✅ We were in Italy.\n\n"
                "Вопросы в Past Simple\n"
                "❌ Where you went?\n"
                "✅ Where did you go?"
            ),
            homework_items=[
                "Exercise 4, page 32",
                "5–7 предложений про последнюю поездку",
                "повторить 8 новых слов",
            ],
            new_cards_count=len(saved_cards),
        )
        self.session.commit()
        await self._enrich_seed_cards(image_queries)
        await self.gateway.send_message(
            chat_id,
            "Тестовые данные готовы ✅\n\n"
            "Профиль: Тест Мария\n"
            "Уроков: 2\n"
            "Draft-карточек: 2\n"
            "Published-карточек: 2\n\n"
            "Откройте /cards для преподавательского WebApp или /start для ученического WebApp.",
        )

    async def _enrich_seed_cards(self, card_queries: list[tuple[VocabularyCard, str]]) -> None:
        if not card_queries or not self.settings.openverse_images_enabled:
            return

        async def enrich_with(client: OpenverseImageClientProtocol) -> None:
            for card, query in card_queries:
                lookup_query, candidate = await lookup_card_image(query, self.settings, client)
                persist_card_image_result(self.session, card, lookup_query, candidate)

        if self.image_client is not None:
            await enrich_with(self.image_client)
        else:
            async with OpenverseImageClient(self.settings) as client:
                await enrich_with(client)

    async def handle_status(self, telegram_user_id: int, chat_id: int) -> None:
        if not await self._ensure_allowed_user_or_admin(telegram_user_id, chat_id):
            return

        user = self.users.get_by_telegram_id(telegram_user_id)
        if user is None and telegram_user_id == self.settings.telegram_admin_id:
            total_lessons = self.lessons.count_all_completed()
            await self.gateway.send_message(
                chat_id,
                "Статус бота\n"
                "Пользователь: администратор\n"
                "Zoom: не применимо\n"
                f"Обработано уроков: {total_lessons}",
            )
            return

        assert user is not None
        zoom_status = "подключён" if self.lessons.has_zoom_connection(user.id) else "не подключён"
        completed_count = self.lessons.count_completed_for_teacher(user.id)
        await self.gateway.send_message(
            chat_id,
            "Статус бота\n" "Пользователь: активен\n" f"Zoom: {zoom_status}\n" f"Обработано уроков: {completed_count}",
        )

    async def handle_last_report(self, telegram_user_id: int, chat_id: int) -> None:
        if not await self._ensure_allowed_user_or_admin(telegram_user_id, chat_id):
            return

        user = self.users.get_by_telegram_id(telegram_user_id)
        if user is None:
            if telegram_user_id == self.settings.telegram_admin_id:
                analysis = self.lessons.latest_analysis()
            else:
                await self.gateway.send_message(chat_id, NO_REPORTS_TEXT)
                return
        else:
            analysis = self.lessons.latest_analysis_for_teacher(user.id)

        if analysis is None:
            await self.gateway.send_message(chat_id, NO_REPORTS_TEXT)
            return

        await send_lesson_report(self.gateway, chat_id, analysis, title="Последний отчёт")

    async def handle_last_error(self, telegram_user_id: int, chat_id: int) -> None:
        if telegram_user_id != self.settings.telegram_admin_id:
            await self.gateway.send_message(chat_id, ADMIN_ONLY_TEXT)
            return

        error = self.lessons.latest_processing_error()
        await self.gateway.send_message(chat_id, f"Последняя ошибка\n{error}" if error else NO_ERRORS_TEXT)

    def _refresh_student_invite_link(self, student) -> str:
        raw_token = generate_invite_token()
        student.invite_token_hash = hash_invite_token(raw_token)
        student.invite_status = "active"
        return build_student_invite_link(self.settings.telegram_bot_username, raw_token)

    def _parse_group_spec(self, group_spec: str) -> tuple[str | None, list[str]]:
        if ":" not in group_spec:
            return None, []
        group_name, raw_members = group_spec.split(":", 1)
        return group_name.strip() or None, self._parse_member_names(raw_members)

    def _parse_member_names(self, raw_members: str) -> list[str]:
        member_names = []
        seen_names = set()
        for raw_name in raw_members.split(","):
            name = raw_name.strip()
            if name and name not in seen_names:
                member_names.append(name)
                seen_names.add(name)
        return member_names

    def _parse_meeting_profile_spec(self, meeting_link: str) -> tuple[str, str | None]:
        if "|" not in meeting_link:
            return meeting_link.strip(), None
        meeting_url, profile_name = meeting_link.split("|", 1)
        normalized_profile_name = profile_name.strip()
        return meeting_url.strip(), normalized_profile_name or None

    async def _handle_group_invite_start(
        self, telegram_user_id: int, chat_id: int, payload: str, display_name: str,
    ) -> bool:
        if telegram_user_id != chat_id:
            return False
        profile_id = group_invite_profile_id(payload)
        profile = (
            self.session.get(LearningProfile, profile_id, with_for_update=True) if profile_id is not None else None
        )
        if profile is None or not matches_group_invite(self.settings, profile, payload):
            self.session.rollback()
            await self.gateway.send_message(
                chat_id, "Ссылка на группу устарела. Попросите новую у преподавателя.",
            )
            return False

        has_workspace = self._is_allowed_teacher(telegram_user_id) or self._has_public_teacher_workspace(
            telegram_user_id,
        )
        can_join_as_student = self.settings.can_switch_cabinets(telegram_user_id)
        if profile.teacher.telegram_user_id == telegram_user_id or (has_workspace and not can_join_as_student):
            self.session.rollback()
            await self.gateway.send_message(chat_id, "Эта ссылка для учеников. Отправьте её в чат группы.")
            return False

        student = self.students.get_by_telegram_user_id(telegram_user_id)
        if student is None:
            # Serialize name allocation among joins for this teacher, even through different groups.
            teacher_lock = select(User.id).where(User.id == profile.teacher_user_id).with_for_update(key_share=True)
            self.session.scalar(teacher_lock)
            student = self.students.get_by_telegram_user_id(telegram_user_id)
            if student is None:
                try:
                    with self.session.begin_nested():
                        student = self.students.create_linked_student(
                            profile.teacher_user_id, telegram_user_id, display_name,
                        )
                except IntegrityError:
                    student = self.students.get_by_telegram_user_id(telegram_user_id)
                    if student is None:
                        raise

        if student.teacher_user_id != profile.teacher_user_id:
            self.session.rollback()
            await self.gateway.send_message(chat_id, "Этот аккаунт уже подключён к другому преподавателю.")
            return False

        self.learning_profiles.add_member_if_missing(profile.id, student.id)
        group_name = profile.name
        self.session.commit()
        await self.gateway.send_webapp_button(
            chat_id,
            f"Вы в группе «{group_name}». Здесь появятся домашние задания и слова после уроков.",
            "Открыть кабинет",
            STUDENT_WEBAPP_URL,
        )
        return True

    async def _handle_student_invite_start(self, telegram_user_id: int, chat_id: int, raw_token: str) -> bool:
        student = self.students.get_by_invite_token_hash(hash_invite_token(raw_token))
        if student is None:
            await self.gateway.send_message(
                chat_id,
                "Ссылка недействительна или устарела. Попросите преподавателя отправить новую ссылку.",
            )
            return False
        if (
            self._has_public_teacher_workspace(telegram_user_id)
            and not self.settings.can_switch_cabinets(telegram_user_id)
        ):
            await self.gateway.send_message(chat_id, "Эта ссылка для учеников. Перешлите её ученику.")
            return False
        linked_student = self.students.get_by_telegram_user_id(telegram_user_id)
        if student.telegram_user_id not in {None, telegram_user_id} or (
            linked_student is not None and linked_student.id != student.id
        ):
            await self.gateway.send_message(
                chat_id, "Это приглашение не подходит для вашего Telegram. Уточните у преподавателя.",
            )
            return False
        student.telegram_user_id = telegram_user_id
        student.invite_status = "used"
        self.session.commit()
        await self._send_student_cards_button(chat_id, student.name)
        return True

    async def _send_student_cards_button(self, chat_id: int, student_name: str) -> None:
        await self.gateway.send_webapp_button(
            chat_id,
            STUDENT_CARDS_WEBAPP_TEXT.format(student_name=student_name),
            "Открыть карточки",
            STUDENT_WEBAPP_URL,
        )

    def _is_allowed_teacher(self, telegram_user_id: int) -> bool:
        return telegram_user_id in self.settings.allowed_teacher_ids

    def _has_public_teacher_workspace(self, telegram_user_id: int) -> bool:
        if not self.settings.public_teacher_registration_enabled:
            return False
        teacher = self.users.get_by_telegram_id(telegram_user_id)
        if teacher is None:
            return False
        return bool(
            self.lessons.has_zoom_connection(teacher.id)
            or self.zoom_meeting_subscriptions.count_active_for_user(teacher.id)
            or self.learning_profiles.get_first_for_teacher(teacher.id)
        )

    def _default_review_profile(self, teacher_user_id: int) -> LearningProfile:
        profiles = self.learning_profiles.list_for_teacher(teacher_user_id)
        if profiles:
            return profiles[0]
        profile, _student = self.learning_profiles.create_individual_profile(
            teacher_user_id=teacher_user_id,
            student_name="Test Student",
        )
        return profile

    async def _send_access_denied(self, chat_id: int, telegram_user_id: int) -> None:
        if self.settings.public_teacher_registration_enabled:
            student = self.students.get_by_telegram_user_id(telegram_user_id)
            if student is not None:
                await self._send_student_cards_button(chat_id, student.name)
                return
            if self.users.get_by_telegram_id(telegram_user_id) is None:
                await self.gateway.send_message(
                    chat_id, "Преподавателям — нажмите /start. Ученикам — откройте приглашение преподавателя.",
                )
                return
        await self.gateway.send_message(
            chat_id,
            ACCESS_DENIED_TEMPLATE.format(telegram_user_id=telegram_user_id),
        )

    async def _ensure_allowed_teacher(self, telegram_user_id: int, chat_id: int) -> bool:
        teacher = self.users.get_by_telegram_id(telegram_user_id)
        if self.settings.zoom_review_access_enabled or self.users.has_teacher_access(
            telegram_user_id, teacher, self.settings,
        ):
            if teacher is None:
                self.users.get_or_create_teacher(telegram_user_id)
                self.session.commit()
            return True
        await self._send_access_denied(chat_id, telegram_user_id)
        return False

    async def _ensure_allowed_teacher_or_zoom_reviewer(self, telegram_user_id: int, chat_id: int) -> bool:
        return await self._ensure_allowed_teacher(telegram_user_id, chat_id)

    async def _ensure_allowed_user_or_admin(self, telegram_user_id: int, chat_id: int) -> bool:
        if (
            telegram_user_id == self.settings.telegram_admin_id
            or self.users.has_teacher_access(
                telegram_user_id, self.users.get_by_telegram_id(telegram_user_id), self.settings,
            )
        ):
            return True
        await self._send_access_denied(chat_id, telegram_user_id)
        return False


