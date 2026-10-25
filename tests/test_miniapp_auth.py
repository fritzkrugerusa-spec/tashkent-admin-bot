import hashlib
import hmac
import json
from urllib.parse import urlencode

import pytest

from app.miniapp.auth import MiniAppAuthError, validate_init_data


BOT_TOKEN = "123456789:test-token"
NOW = 1_800_000_000


def signed_init_data(*, auth_date=NOW, user=None, extra=None):
    values = {
        "auth_date": str(auth_date),
        "query_id": "AAHdF6IQAAAAAN0XohDhrOrc",
        "user": json.dumps(
            user
            or {
                "id": 6200000062,
                "first_name": "Алексей",
                "last_name": "Морозов",
                "username": "alex_morozov",
                "language_code": "ru",
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ),
    }
    values.update(extra or {})
    check_string = "\n".join(f"{key}={values[key]}" for key in sorted(values))
    secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
    values["hash"] = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    return urlencode(values)


def test_valid_init_data_returns_allowlisted_telegram_user():
    result = validate_init_data(
        signed_init_data(),
        bot_token=BOT_TOKEN,
        max_age_seconds=600,
        now=NOW,
    )

    assert result.id == 6200000062
    assert result.first_name == "Алексей"
    assert result.last_name == "Морозов"
    assert result.username == "alex_morozov"
    assert result.language_code == "ru"


@pytest.mark.parametrize(
    "payload",
    [
        signed_init_data() + "&role=leader",
        signed_init_data(auth_date=NOW - 601),
        signed_init_data(user={"first_name": "Без ID"}),
        signed_init_data(extra={"user": "{broken"}),
        "auth_date=1800000000&user=%7B%7D",
    ],
)
def test_invalid_init_data_raises_same_domain_error(payload):
    with pytest.raises(MiniAppAuthError, match="Telegram authorization failed"):
        validate_init_data(
            payload,
            bot_token=BOT_TOKEN,
            max_age_seconds=600,
            now=NOW,
        )


def test_future_auth_date_is_rejected():
    with pytest.raises(MiniAppAuthError):
        validate_init_data(
            signed_init_data(auth_date=NOW + 31),
            bot_token=BOT_TOKEN,
            max_age_seconds=600,
            now=NOW,
        )


def test_duplicate_fields_are_rejected():
    payload = signed_init_data() + "&auth_date=1800000000"

    with pytest.raises(MiniAppAuthError):
        validate_init_data(payload, bot_token=BOT_TOKEN, max_age_seconds=600, now=NOW)


@pytest.mark.parametrize(
    ("payload", "expected_reason"),
    [
        ("", "missing_or_oversized_payload"),
        ("broken-field", "malformed_or_duplicate_fields"),
        ("auth_date=1800000000&user=%7B%7D", "missing_or_invalid_hash"),
        (signed_init_data() + "&tampered=1", "signature_mismatch"),
        (signed_init_data(auth_date=NOW - 601), "expired_auth_date"),
        (signed_init_data(auth_date=NOW + 31), "future_auth_date"),
        (signed_init_data(user={"first_name": "Без ID"}), "invalid_user"),
    ],
)
def test_auth_error_exposes_only_safe_diagnostic_reason(payload, expected_reason):
    with pytest.raises(MiniAppAuthError) as raised:
        validate_init_data(
            payload,
            bot_token=BOT_TOKEN,
            max_age_seconds=600,
            now=NOW,
        )

    assert str(raised.value) == "Telegram authorization failed"
    assert raised.value.reason == expected_reason
