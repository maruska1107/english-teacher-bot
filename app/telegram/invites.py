import re
from base64 import urlsafe_b64encode
from hashlib import sha256
from hmac import compare_digest, digest
from secrets import token_urlsafe

from app.core.config import Settings
from app.models import LearningProfile

_GROUP_PAYLOAD = re.compile(r"group_([1-9][0-9]{0,9})_[A-Za-z0-9_-]{24}")


def generate_invite_token() -> str:
    return token_urlsafe(24)


def hash_invite_token(token: str) -> str:
    return sha256(token.encode("utf-8")).hexdigest()


def build_student_invite_link(bot_username: str, raw_token: str) -> str:
    return f"https://t.me/{bot_username}?start=student_{raw_token}"


def _group_invite_payload(settings: Settings, profile: LearningProfile) -> str | None:
    if profile.profile_type != "group" or profile.group_invite_nonce is None or settings.telegram_bot_token is None:
        return None
    data = f"tutorhelper/group/v1:{profile.id}:{profile.group_invite_nonce}".encode()
    signature = digest(settings.telegram_bot_token.get_secret_value().encode(), data, "sha256")[:18]
    return f"group_{profile.id}_{urlsafe_b64encode(signature).decode('ascii')}"


def build_group_invite_link(settings: Settings, profile: LearningProfile) -> str | None:
    payload = _group_invite_payload(settings, profile)
    return f"https://t.me/{settings.telegram_bot_username}?start={payload}" if payload else None


def group_invite_profile_id(payload: str) -> int | None:
    match = _GROUP_PAYLOAD.fullmatch(payload)
    if match is None:
        return None
    profile_id = int(match[1])
    return profile_id if profile_id <= 2_147_483_647 else None


def matches_group_invite(settings: Settings, profile: LearningProfile, payload: str) -> bool:
    expected = _group_invite_payload(settings, profile)
    return expected is not None and compare_digest(expected, payload)
