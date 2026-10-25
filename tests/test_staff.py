from app.handlers.staff import filter_staff, page_staff
from app.models import Administrator


def make_admin(row, nickname, active=True):
    return Administrator(row, row + 100, nickname, "Хелпер", "1", "01.01.2026", 0, {}, is_active=active)


def test_staff_search_is_case_insensitive_and_hides_inactive():
    admins = [
        make_admin(2, "Alpha_Admin"),
        make_admin(3, "beta_Admin"),
        make_admin(4, "Alpha_Old", active=False),
    ]

    assert [item.nickname for item in filter_staff(admins, "ALPHA")] == ["Alpha_Admin"]


def test_staff_pages_have_ten_items_and_clamp_page_number():
    admins = [make_admin(index + 2, f"Admin_{index:02d}") for index in range(23)]

    first, first_page, total_pages = page_staff(admins, 0)
    last, last_page, _ = page_staff(admins, 99)

    assert len(first) == 10
    assert first_page == 0
    assert total_pages == 3
    assert len(last) == 3
    assert last_page == 2
