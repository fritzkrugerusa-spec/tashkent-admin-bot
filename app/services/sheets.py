import asyncio
from dataclasses import replace
from datetime import datetime, timezone
import re
from pathlib import Path
from time import monotonic
from typing import Any

import gspread

from ..models import Administrator, Product, parse_bool, parse_int


ADMIN_COLUMNS: dict[str, str] = {
    # Основные данные администратора.
    "nickname": "A",
    "position": "B",
    "admin_level": "C",
    "appointed_at": "D",
    "points": "E",
    # Статистика администратора.
    "completed_norms": "F",
    "reprimands": "G",
    "inactives": "H",
    "warnings": "I",
    "meetings": "J",
    # Доступ к боту и дополнительные данные.
    "telegram_id": "K",
    "telegram_username": "L",
    "is_active": "M",
}

ADMIN_STAT_FIELDS = (
    "completed_norms",
    "reprimands",
    "inactives",
    "warnings",
    "meetings",
)


def column_letter_to_number(letter: str) -> int:
    """Convert a Google Sheets column letter (A, J, AA) to a 1-based number."""
    normalized = str(letter).strip().upper()
    if not normalized or not normalized.isalpha() or not normalized.isascii():
        raise ValueError(f"Некорректная буква колонки Google Sheets: {letter!r}")
    result = 0
    for character in normalized:
        result = result * 26 + ord(character) - ord("A") + 1
    return result


def admin_cell(row: list[str], field: str) -> str:
    """Read an administrator field using the letter configured in ADMIN_COLUMNS."""
    try:
        column = ADMIN_COLUMNS[field]
    except KeyError as exc:
        raise KeyError(f"Неизвестное поле таблицы администрации: {field}") from exc
    index = column_letter_to_number(column) - 1
    return row[index] if index < len(row) else ""


def normalize_header(value: str) -> str:
    return re.sub(r"\s+", " ", str(value).strip().lower().replace("ё", "е"))


class SheetsService:
    ADMIN_CACHE_TTL = 15.0
    PRODUCT_CACHE_TTL = 60.0

    def __init__(self, credentials_file: str, spreadsheet_id: str, admin_tab: str, store_tab: str):
        self.credentials_file = Path(credentials_file)
        self.spreadsheet_id = spreadsheet_id
        self.admin_tab = admin_tab
        self.store_tab = store_tab
        self._spreadsheet = None
        self._admins_cache: tuple[Administrator, ...] | None = None
        self._admins_cached_at = 0.0
        self._products_cache: tuple[Product, ...] | None = None
        self._products_cached_at = 0.0
        self._io_lock = asyncio.Lock()
        self._requests_total = 0
        self._errors_total = 0
        self._last_success_at: str | None = None
        self._last_error_at: str | None = None
        self._last_error_type: str | None = None
        self._last_latency_ms: float | None = None

    async def _read_with_telemetry(self, loader):
        started = monotonic()
        self._requests_total += 1
        try:
            result = await asyncio.to_thread(loader)
        except Exception as error:
            self._errors_total += 1
            self._last_error_at = datetime.now(timezone.utc).isoformat()
            self._last_error_type = type(error).__name__
            self._last_latency_ms = round((monotonic() - started) * 1000, 2)
            raise
        self._last_success_at = datetime.now(timezone.utc).isoformat()
        self._last_error_type = None
        self._last_latency_ms = round((monotonic() - started) * 1000, 2)
        return result

    def diagnostics(self) -> dict[str, Any]:
        if self._last_error_at and (self._last_success_at is None or self._last_error_at >= self._last_success_at):
            status = "DEGRADED"
        elif self._last_success_at:
            status = "AVAILABLE"
        else:
            status = "DATA_UNAVAILABLE"
        return {
            "status": status,
            "requests_total": self._requests_total,
            "errors_total": self._errors_total,
            "last_success_at": self._last_success_at,
            "last_error_at": self._last_error_at,
            "last_error_type": self._last_error_type,
            "last_latency_ms": self._last_latency_ms,
            "admin_cache_loaded": self._admins_cache is not None,
            "product_cache_loaded": self._products_cache is not None,
            "quota": "DATA_UNAVAILABLE",
            "pending_operations": "DATA_UNAVAILABLE",
            "conflicts": "DATA_UNAVAILABLE",
        }

    def _open(self):
        if self._spreadsheet is None:
            client = gspread.service_account(filename=str(self.credentials_file))
            self._spreadsheet = client.open_by_key(self.spreadsheet_id)
        return self._spreadsheet

    def _admins_sync(self) -> list[Administrator]:
        worksheet = self._open().worksheet(self.admin_tab)
        values = worksheet.get_all_values()
        if not values:
            return []
        rows: list[Administrator] = []
        for row_number, row in enumerate(values[1:], start=2):
            nickname = admin_cell(row, "nickname")
            if not nickname.strip():
                continue
            raw_id = admin_cell(row, "telegram_id")
            telegram_id = parse_int(raw_id, default=-1)
            stats = {
                field: str(value)
                for field in ADMIN_STAT_FIELDS
                if str(value := admin_cell(row, field)).strip()
            }
            rows.append(
                Administrator(
                    row_number=row_number,
                    telegram_id=None if telegram_id < 0 else telegram_id,
                    nickname=str(nickname).strip(),
                    position=str(admin_cell(row, "position")).strip(),
                    admin_level=str(admin_cell(row, "admin_level")).strip(),
                    appointed_at=str(admin_cell(row, "appointed_at")).strip(),
                    points=parse_int(admin_cell(row, "points")),
                    stats=stats,
                    telegram_username=str(admin_cell(row, "telegram_username")).strip(),
                    is_active=parse_bool(admin_cell(row, "is_active"), default=True),
                )
            )
        return rows

    async def list_admins(self, force_refresh: bool = False) -> list[Administrator]:
        now = monotonic()
        if not force_refresh and self._admins_cache is not None and now - self._admins_cached_at < self.ADMIN_CACHE_TTL:
            return list(self._admins_cache)
        async with self._io_lock:
            now = monotonic()
            if not force_refresh and self._admins_cache is not None and now - self._admins_cached_at < self.ADMIN_CACHE_TTL:
                return list(self._admins_cache)
            admins = tuple(await self._read_with_telemetry(self._admins_sync))
            self._admins_cache = admins
            self._admins_cached_at = monotonic()
            return list(admins)

    async def find_by_telegram_id(self, telegram_id: int, force_refresh: bool = False) -> Administrator | None:
        admins = await self.list_admins(force_refresh=force_refresh)
        return next((admin for admin in admins if admin.telegram_id == telegram_id and admin.is_active), None)

    async def find_by_nickname(self, nickname: str, force_refresh: bool = False) -> Administrator | None:
        admins = await self.list_admins(force_refresh=force_refresh)
        needle = nickname.casefold().strip()
        return next((admin for admin in admins if admin.nickname.casefold() == needle and admin.is_active), None)

    async def find_by_row_number(self, row_number: int, force_refresh: bool = False) -> Administrator | None:
        admins = await self.list_admins(force_refresh=force_refresh)
        return next((admin for admin in admins if admin.row_number == row_number and admin.is_active), None)

    def _add_points_sync(self, admin: Administrator, points: int) -> int:
        worksheet = self._open().worksheet(self.admin_tab)
        points_column = column_letter_to_number(ADMIN_COLUMNS["points"])
        new_points = admin.points + points
        worksheet.update_cell(admin.row_number, points_column, new_points)
        return new_points

    async def add_points(self, admin: Administrator, points: int) -> int:
        async with self._io_lock:
            admins = await asyncio.to_thread(self._admins_sync)
            current = next(
                (item for item in admins if item.telegram_id == admin.telegram_id),
                None,
            )
            if current is None:
                raise RuntimeError("Администратор больше не найден в таблице")
            result = await asyncio.to_thread(self._add_points_sync, current, points)
            self._admins_cache = None
            return result

    async def spend_points(self, telegram_id: int, amount: int) -> int | None:
        """Atomically re-read and spend points for one bot process."""
        async with self._io_lock:
            admins = await asyncio.to_thread(self._admins_sync)
            current = next(
                (item for item in admins if item.telegram_id == telegram_id and item.is_active),
                None,
            )
            if current is None or current.points < amount:
                self._admins_cache = tuple(admins)
                self._admins_cached_at = monotonic()
                return None
            new_balance = current.points - amount
            await asyncio.to_thread(self._set_points_sync, current, new_balance)
            self._admins_cache = None
            return new_balance

    def _set_points_sync(self, admin: Administrator, points: int) -> int:
        worksheet = self._open().worksheet(self.admin_tab)
        points_column = column_letter_to_number(ADMIN_COLUMNS["points"])
        worksheet.update_cell(admin.row_number, points_column, points)
        return points

    async def sync_points(self, telegram_id: int, expected_points: int, target_points: int) -> bool | None:
        """Idempotent compare-and-set used only by the controlled outbox sync."""
        async with self._io_lock:
            admins = await asyncio.to_thread(self._admins_sync)
            current = next((item for item in admins if item.telegram_id == telegram_id and item.is_active), None)
            if current is None:
                self._admins_cache = tuple(admins)
                self._admins_cached_at = monotonic()
                return None
            if current.points == target_points:
                self._admins_cache = tuple(admins)
                self._admins_cached_at = monotonic()
                return True
            if current.points != expected_points:
                self._admins_cache = tuple(admins)
                self._admins_cached_at = monotonic()
                return None
            await asyncio.to_thread(self._set_points_sync, current, target_points)
            self._admins_cache = None
            return True

    def _update_position_sync(self, admin: Administrator, new_position: str) -> None:
        worksheet = self._open().worksheet(self.admin_tab)
        position_column = column_letter_to_number(ADMIN_COLUMNS["position"])
        worksheet.update_cell(admin.row_number, position_column, new_position)

    async def update_position(
        self,
        row_number: int,
        nickname: str,
        expected_position: str,
        new_position: str,
    ) -> Administrator | None:
        """Update a position only when the fresh row still matches the reviewed card."""
        async with self._io_lock:
            admins = await asyncio.to_thread(self._admins_sync)
            current = next(
                (
                    item
                    for item in admins
                    if item.row_number == row_number
                    and item.nickname.casefold() == nickname.casefold()
                    and item.is_active
                ),
                None,
            )
            if current is None or current.position != expected_position:
                self._admins_cache = tuple(admins)
                self._admins_cached_at = monotonic()
                return None
            await asyncio.to_thread(self._update_position_sync, current, new_position)
            self._admins_cache = None
            return replace(current, position=new_position)

    def _products_sync(self) -> list[Product]:
        worksheet = self._open().worksheet(self.store_tab)
        values = worksheet.get_all_values()
        if not values:
            return []
        headers = [normalize_header(value) for value in values[0]]
        result: list[Product] = []
        for row in values[1:]:
            data: dict[str, Any] = {headers[i]: row[i] if i < len(row) else "" for i in range(len(headers))}
            product_id = str(data.get("product_id") or data.get("id") or "").strip()
            if not product_id:
                continue
            raw_stock = str(data.get("stock", "")).strip()
            result.append(Product(
                product_id=product_id,
                name=str(data.get("name") or data.get("название") or "").strip(),
                description=str(data.get("description") or data.get("описание") or "").strip(),
                price_points=parse_int(data.get("price_points") or data.get("цена")),
                stock=None if raw_stock == "" else parse_int(raw_stock),
                is_active=parse_bool(data.get("is_active") or data.get("активен"), default=True),
            ))
        return result

    async def list_products(self, force_refresh: bool = False) -> list[Product]:
        now = monotonic()
        if not force_refresh and self._products_cache is not None and now - self._products_cached_at < self.PRODUCT_CACHE_TTL:
            return list(self._products_cache)
        async with self._io_lock:
            now = monotonic()
            if not force_refresh and self._products_cache is not None and now - self._products_cached_at < self.PRODUCT_CACHE_TTL:
                return list(self._products_cache)
            products = tuple(await self._read_with_telemetry(self._products_sync))
            self._products_cache = products
            self._products_cached_at = monotonic()
            return list(products)
