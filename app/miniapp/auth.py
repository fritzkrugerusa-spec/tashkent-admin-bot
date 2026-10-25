import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qsl, urlsplit


MAX_INIT_DATA_BYTES = 8192
MAX_FUTURE_SKEW_SECONDS = 30


class MiniAppAuthError(ValueError):
    def __init__(self, reason: str = "invalid_payload") -> None:
        self.reason = reason
        super().__init__("Telegram authorization failed")


@dataclass(frozen=True, slots=True)
class TelegramWebAppUser:
    id: int
    first_name: str
    last_name: str
    username: str
    language_code: str
    photo_url: str = ""


def _safe_text(value: Any, *, max_length: int) -> str:
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > max_length:
        raise MiniAppAuthError("invalid_user")
    return value


def _safe_photo_url(value: Any) -> str:
    photo_url = _safe_text(value, max_length=2048)
    if not photo_url:
        return ""
    parsed = urlsplit(photo_url)
    return photo_url if parsed.scheme == "https" and parsed.hostname else ""


def validate_init_data(
    raw_init_data: str,
    *,
    bot_token: str,
    max_age_seconds: int,
    now: int | None = None,
) -> TelegramWebAppUser:
    """Validate Telegram Mini App initData and return an allowlisted user."""
    if not raw_init_data or len(raw_init_data.encode("utf-8")) > MAX_INIT_DATA_BYTES:
        raise MiniAppAuthError("missing_or_oversized_payload")

    try:
        pairs = parse_qsl(raw_init_data, keep_blank_values=True, strict_parsing=True)
    except ValueError as error:
        raise MiniAppAuthError("malformed_or_duplicate_fields") from error

    if not pairs or len({key for key, _value in pairs}) != len(pairs):
        raise MiniAppAuthError("malformed_or_duplicate_fields")

    values = dict(pairs)
    received_hash = values.pop("hash", "")
    if len(received_hash) != 64:
        raise MiniAppAuthError("missing_or_invalid_hash")

    data_check_string = "\n".join(
        f"{key}={value}" for key, value in sorted(values.items())
    )
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected_hash = hmac.new(
        secret_key,
        data_check_string.encode(),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(received_hash, expected_hash):
        raise MiniAppAuthError("signature_mismatch")

    try:
        auth_date = int(values["auth_date"])
    except (KeyError, TypeError, ValueError) as error:
        raise MiniAppAuthError("invalid_auth_date") from error

    current_time = int(time.time()) if now is None else int(now)
    age = current_time - auth_date
    if age > max_age_seconds:
        raise MiniAppAuthError("expired_auth_date")
    if age < -MAX_FUTURE_SKEW_SECONDS:
        raise MiniAppAuthError("future_auth_date")

    try:
        user_data = json.loads(values["user"])
    except (KeyError, TypeError, json.JSONDecodeError) as error:
        raise MiniAppAuthError("invalid_user") from error
    if not isinstance(user_data, dict):
        raise MiniAppAuthError("invalid_user")
    telegram_id = user_data.get("id")
    if isinstance(telegram_id, bool) or not isinstance(telegram_id, int) or telegram_id <= 0:
        raise MiniAppAuthError("invalid_user")

    return TelegramWebAppUser(
        id=telegram_id,
        first_name=_safe_text(user_data.get("first_name"), max_length=128),
        last_name=_safe_text(user_data.get("last_name"), max_length=128),
        username=_safe_text(user_data.get("username"), max_length=64),
        language_code=_safe_text(user_data.get("language_code"), max_length=16),
        photo_url=_safe_photo_url(user_data.get("photo_url")),
    )
