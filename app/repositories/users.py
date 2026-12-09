from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Student, User


class UserRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_telegram_id(self, telegram_user_id: int) -> User | None:
        return self.session.scalar(select(User).where(User.telegram_user_id == telegram_user_id))

    def has_teacher_access(self, telegram_user_id: int, teacher: User | None, settings: Settings) -> bool:
        if telegram_user_id in settings.allowed_teacher_ids:
            return True
        if teacher is None:
            return False
        if settings.zoom_review_access_enabled:
            return True
        if not settings.public_teacher_registration_enabled or not teacher.is_active or teacher.role != "teacher":
            return False
        return self.session.scalar(select(Student.id).where(Student.telegram_user_id == telegram_user_id)) is None

    def get_or_create_teacher(self, telegram_user_id: int) -> User:
        user = self.get_by_telegram_id(telegram_user_id)
        if user is not None:
            if not user.is_active:
                user.is_active = True
            return user

        user = User(telegram_user_id=telegram_user_id, role="teacher", is_active=True)
        self.session.add(user)
        self.session.flush()
        return user
