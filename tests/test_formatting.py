from app.formatting import (
    format_administration_list,
    format_statistics,
    format_welcome,
    parse_non_negative_int,
)
from app.models import Administrator


def test_format_statistics_contains_user_fields_and_escapes_html():
    admin = Administrator(2, 123, "Nick<&", "Главный Администратор", "5", "23.09.2026", 12, {"выговоры": "0/3"})
    text = format_statistics(admin)
    assert "Nick&lt;&amp;" in text
    assert "Админ-баллы: <b>12</b>" in text
    assert "Выговоры: <b>0/3</b>" in text


def test_welcome_is_personal_and_contains_role():
    admin = Administrator(2, 123, "Test_Admin", "Главный Администратор", "5", "23.09.2026", 12, {})
    text = format_welcome(admin)
    assert "Добро пожаловать" in text
    assert "Test_Admin" in text
    assert "Главный Администратор" in text


def test_administration_list_has_count_and_usernames():
    admins = [
        Administrator(2, 123, "First_Admin", "Администратор", "3", "01.01.2026", 1, {}, "first"),
        Administrator(3, 456, "Second_Admin", "Администратор", "3", "02.01.2026", 2, {}),
    ]
    text = format_administration_list(admins)
    assert "Всего активных: <b>2</b>" in text
    assert "@first" in text
    assert "контакт не указан" in text


def test_parse_non_negative_int_rejects_invalid_and_limits_large_values():
    assert parse_non_negative_int("0") == 0
    assert parse_non_negative_int(" 12 ") == 12
    assert parse_non_negative_int("-1") is None
    assert parse_non_negative_int("abc") is None
    assert parse_non_negative_int("10001") is None
