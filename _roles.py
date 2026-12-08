from __future__ import annotations

STAFF_ROLES = ('MANAGER', 'ADMIN', 'OWNER')
ADMIN_ROLES = ('ADMIN', 'OWNER')

ROLE_COLORS = {
    'OWNER': (0.72, 0.35, 1.0),
    'ADMIN': (1.0, 0.35, 0.35),
    'MANAGER': (0.95, 0.75, 0.2),
}


def is_staff_role(role: str) -> bool:
    return role in STAFF_ROLES


def is_admin_role(role: str) -> bool:
    return role in ADMIN_ROLES


def can_sanitize(caller_role: str, target_role: str) -> bool:
    if target_role == 'OWNER':
        return False
    if caller_role in ('OWNER', 'ADMIN'):
        return True
    if caller_role == 'MANAGER':
        return target_role in ('USER', 'MANAGER')
    return False


def can_delete(caller_role: str, target_role: str) -> bool:
    if target_role == 'OWNER':
        return False
    if caller_role == 'OWNER':
        return True
    if caller_role == 'ADMIN':
        return target_role in ('USER', 'MANAGER')
    return False


def can_change_role(caller_role: str, target_role: str, new_role: str | None = None) -> bool:
    if target_role == 'OWNER':
        return False
    if new_role is not None and new_role not in ('USER', 'MANAGER', 'ADMIN'):
        return False
    if caller_role == 'OWNER':
        return True
    if caller_role == 'ADMIN':
        return new_role != 'ADMIN'
    return False


def assignable_roles(caller_role: str) -> list[str]:
    if caller_role == 'OWNER':
        return ['USER', 'MANAGER', 'ADMIN']
    if caller_role == 'ADMIN':
        return ['USER', 'MANAGER']
    return ['USER']
