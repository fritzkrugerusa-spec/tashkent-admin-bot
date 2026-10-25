from dataclasses import dataclass
from typing import Any


AdminStats = dict[str, str]


@dataclass(frozen=True)
class Administrator:
    row_number: int
    telegram_id: int | None
    nickname: str
    position: str
    admin_level: str
    appointed_at: str
    points: int
    stats: AdminStats
    telegram_username: str = ""
    is_active: bool = True

    @property
    def is_leadership(self) -> bool:
        return self.position in {
            "Главный Администратор",
            "Основной зам. главного администратора",
            "Заместитель главного администратора",
        }


@dataclass(frozen=True)
class Product:
    product_id: str
    name: str
    description: str
    price_points: int
    stock: int | None
    is_active: bool


def parse_int(value: Any, default: int = 0) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def parse_bool(value: Any, default: bool = True) -> bool:
    if value is None or str(value).strip() == "":
        return default
    return str(value).strip().lower() in {"1", "true", "да", "yes", "активен", "активна"}
