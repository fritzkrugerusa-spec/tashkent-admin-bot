from __future__ import annotations

from enum import StrEnum


class Permission(StrEnum):
    REPORTS_READ = "reports.read"
    REPORTS_CREATE = "reports.create"
    REPORTS_APPROVE = "reports.approve"
    STAFF_READ = "staff.read"
    STAFF_MANAGE = "staff.manage"
    ROLES_ASSIGN = "roles.assign"
    WALLET_READ = "wallet.read"
    WALLET_ADJUST = "wallet.adjust"
    STORE_PURCHASE = "store.purchase"
    BROADCAST_CREATE = "broadcast.create"
    AUDIT_READ = "audit.read"
    SECURITY_SESSIONS_REVOKE = "security.sessions.revoke"
    OWNER_DASHBOARD_ACCESS = "owner.dashboard.access"


# Exact legacy strings are intentionally explicit. The typo is retained as a
# compatibility alias; fuzzy prefix/substring matching is not authorization.
CHIEF_ROLE_ALIASES = frozenset({
    "главный администратор",
    "главный администатор",
})


def normalize_role(value: str) -> str:
    return " ".join(str(value).strip().casefold().split())


def is_chief_role(value: str) -> bool:
    return normalize_role(value) in CHIEF_ROLE_ALIASES


def has_role(value: str, allowed_roles: frozenset[str] | set[str] | tuple[str, ...]) -> bool:
    normalized = normalize_role(value)
    return normalized in {normalize_role(role) for role in allowed_roles}


def permissions_for_role(value: str, leadership_roles: frozenset[str]) -> frozenset[Permission]:
    permissions: set[Permission] = {Permission.REPORTS_CREATE, Permission.STORE_PURCHASE}
    if has_role(value, leadership_roles) or is_chief_role(value):
        permissions.update({
            Permission.REPORTS_READ,
            Permission.REPORTS_APPROVE,
            Permission.STAFF_READ,
            Permission.BROADCAST_CREATE,
        })
    if is_chief_role(value):
        permissions.update({Permission.STAFF_MANAGE, Permission.ROLES_ASSIGN})
    return frozenset(permissions)
