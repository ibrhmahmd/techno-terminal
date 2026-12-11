"""
app/modules/auth/constants.py
──────────────────────────────
Auth-domain constants: role definitions and validators.
"""
from enum import Enum
from typing import Literal, TypeAlias


class UserRole(str, Enum):
    """User roles for the application."""
    ADMIN = "admin"
    INSTRUCTOR = "instructor"
    SYSTEM_ADMIN = "system_admin"


# The roles an admin may assign through the API (#150). Instructor is deliberately excluded (#194).
UserRoleValue: TypeAlias = Literal["admin", "system_admin"]


# Precomputed set of all valid role string values for fast O(1) membership tests.
ALL_ROLE_VALUES: frozenset[str] = frozenset(role.value for role in UserRole)


def is_valid_role(value: str) -> bool:
    """Returns True if *value* is a recognised role string."""
    return value in ALL_ROLE_VALUES


def login_email(username: str) -> str:
    """The Supabase Auth email a login signs in with: the username itself when it is an
    address, else ``<username>@system.local`` (how provisioning creates it)."""
    return username if "@" in username else f"{username}@system.local"
