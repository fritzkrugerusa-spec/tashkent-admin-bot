from functools import cached_property
from ipaddress import ip_address
from urllib.parse import urlsplit, urlunsplit

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    bot_token: str = Field(min_length=10)
    google_service_account_file: str
    google_spreadsheet_id: str
    admin_worksheet: str = "Администрация"
    store_worksheet: str = "Магазин"
    report_chat_id: int
    report_thread_id: int
    purchase_thread_id: int = 0
    report_points: int = Field(default=1, ge=1, le=100)
    database_path: str = "bot.sqlite3"
    administration_roles: str
    staff_positions: str = ""
    mini_app_enabled: bool = False
    mini_app_url: str = ""
    mini_app_auth_max_age_seconds: int = Field(default=600, ge=60, le=3600)
    enable_rest_api_v1: bool = False
    enable_new_auth: bool = False
    enable_new_wallet: bool = False
    enable_owner_dashboard: bool = False
    enable_advanced_monitoring: bool = False
    enable_new_google_sync: bool = False
    enable_outbox_worker: bool = False
    owner_telegram_ids: str = ""
    owner_totp_secrets_json: str = ""
    owner_session_ttl_seconds: int = Field(default=900, ge=60, le=3600)
    api_session_ttl_seconds: int = Field(default=900, ge=60, le=3600)

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @cached_property
    def mini_app_public_url(self) -> str:
        return self.mini_app_url.strip().rstrip("/")

    @cached_property
    def mini_app_url_is_safe(self) -> bool:
        parsed = urlsplit(self.mini_app_public_url)
        if not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            return False
        is_loopback = parsed.hostname.casefold() == "localhost"
        try:
            is_loopback = is_loopback or ip_address(parsed.hostname).is_loopback
        except ValueError:
            pass
        return parsed.scheme.casefold() == "https" or (
            parsed.scheme.casefold() == "http" and is_loopback
        )

    @property
    def mini_app_is_configured(self) -> bool:
        return self.mini_app_enabled and self.mini_app_url_is_safe

    @cached_property
    def owner_ids(self) -> frozenset[int]:
        result: set[int] = set()
        for raw in self.owner_telegram_ids.split(","):
            try:
                value = int(raw.strip())
            except (TypeError, ValueError):
                continue
            if value > 0:
                result.add(value)
        return frozenset(result)

    @cached_property
    def owner_dashboard_public_url(self) -> str:
        if not self.mini_app_url_is_safe:
            return ""
        parsed = urlsplit(self.mini_app_public_url)
        return urlunsplit((parsed.scheme, parsed.netloc, "/owner", "", ""))

    @cached_property
    def leadership_roles(self) -> frozenset[str]:
        return frozenset(role.strip() for role in self.administration_roles.split(",") if role.strip())

    @cached_property
    def allowed_staff_positions(self) -> tuple[str, ...]:
        positions: list[str] = []
        seen: set[str] = set()
        for raw_position in self.staff_positions.split(","):
            position = raw_position.strip()
            normalized = position.casefold()
            if position and normalized not in seen:
                positions.append(position)
                seen.add(normalized)
        return tuple(positions)
