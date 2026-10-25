from app.core.security import Permission, is_chief_role, permissions_for_role


def test_chief_authorization_uses_exact_legacy_aliases_not_fuzzy_matching():
    assert is_chief_role("Главный Администратор")
    assert is_chief_role("Главный Администатор")
    assert not is_chief_role("Главный Администратор стажёр")
    assert not is_chief_role("Главнокомандующий администратор")


def test_permissions_are_deny_by_default_and_escalate_only_for_exact_role():
    regular = permissions_for_role("Администратор", frozenset({"Руководитель"}))
    chief = permissions_for_role("Главный Администратор", frozenset({"Руководитель"}))

    assert Permission.STORE_PURCHASE in regular
    assert Permission.ROLES_ASSIGN not in regular
    assert Permission.ROLES_ASSIGN in chief
