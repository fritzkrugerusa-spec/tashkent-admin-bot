from app.models import parse_bool, parse_int


def test_parse_helpers_are_safe_for_sheet_values():
    assert parse_int("12") == 12
    assert parse_int("0/3", default=-1) == -1
    assert parse_bool("да") is True
    assert parse_bool("нет") is False
    assert parse_bool("") is True
