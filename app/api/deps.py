"""
app/api/deps.py
───────────────
Shared FastAPI dependencies (ADR-0002): everything module-specific lives in
``app/modules/<module>/api/deps.py``.

  1. ``get_uow`` / ``UoW``: the per-request Unit of Work (ADR-0001).
  2. ``get_current_user``: validates the Supabase JWT and loads the local user.
  3. Role guards: ``require_admin``, ``require_system_admin``, ``require_any``.
"""
import hmac
import logging
from typing import Annotated, Generator, Optional

import logfire
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import settings
from app.db.uow import UnitOfWork, unit_of_work
from app.core.jwt_verify import signed_with_project_key, verify_supabase_jwt
from app.core.supabase_clients import get_supabase_anon, get_supabase_admin
from app.modules.auth import User
from app.modules.auth.constants import UserRole
from app.shared.exceptions import ForbiddenError

logger = logging.getLogger(__name__)

# ── Infrastructure ─────────────────────────────────────────────────────────────

http_bearer = HTTPBearer(auto_error=True)


def get_uow() -> Generator[UnitOfWork, None, None]:
    """Per-request UnitOfWork. Uncommitted work is rolled back on exit; never commits."""
    with unit_of_work() as uow:
        yield uow


# scope="function" ends the dependency before the response is sent, so a
# failed commit surfaces as an error response instead of a 200 already sent.
UoW = Annotated[UnitOfWork, Depends(get_uow, scope="function")]


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(http_bearer),
) -> User:
    """
    Validates the Bearer JWT (locally via JWKS, or with Supabase when
    AUTH_VERIFY_MODE=remote) and returns the mapped local User.
    Plain ``def`` so FastAPI runs the blocking verify and DB lookup in the threadpool.
    Raises 401 for missing/invalid tokens, 403 for inactive accounts.
    """
    token = credentials.credentials
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        # Local only for JWKS-signed tokens; anything else (e.g. a legacy HS256
        # project) falls back to asking Supabase, so it is never trusted unverified.
        if settings.auth_verify_mode == "remote" or not signed_with_project_key(token):
            auth_response = get_supabase_anon().auth.get_user(token)
            if not auth_response or not auth_response.user:
                raise credentials_exception
            supabase_uid = auth_response.user.id
        else:
            supabase_uid = verify_supabase_jwt(token)

    except HTTPException:
        raise
    except Exception as e:
        logger.warning("JWT validation failed: %s", type(e).__name__)
        raise credentials_exception

    from app.modules.auth import lookup_user_by_supabase_uid

    user = lookup_user_by_supabase_uid(supabase_uid)
    if user is None:
        raise credentials_exception

    if not user.is_active:
        raise ForbiddenError("Inactive user")

    return user


# ── Role Guards ────────────────────────────────────────────────────────────────

def _require_roles(*roles: UserRole):
    """
    Factory that returns a FastAPI dependency enforcing one of the given roles.

    Usage:
        @router.post("/something")
        def do_thing(_user: User = Depends(require_admin)):
            ...
    """
    role_values = {r.value for r in roles}

    async def _guard(user: User = Depends(get_current_user)) -> User:
        if user.role not in role_values:
            raise ForbiddenError(f"Access denied. Required role(s): {sorted(role_values)}")
        return user

    return _guard


# Convenience shortcuts — use these directly in router Depends() calls.
require_admin = _require_roles(
    UserRole.ADMIN,
    UserRole.SYSTEM_ADMIN,
)
require_system_admin = _require_roles(UserRole.SYSTEM_ADMIN)
# Every staff role (admins and instructors); unlike require_any it rejects any future non-staff role.
require_staff = _require_roles(UserRole.ADMIN, UserRole.SYSTEM_ADMIN, UserRole.INSTRUCTOR)
# Any valid, active, authenticated user.
require_any = get_current_user


def verify_internal_trigger_secret(
    x_internal_trigger_secret: Optional[str] = Header(default=None),
) -> None:
    """Verify the internal trigger secret header (pg_cron callers).

    Returns 401 in ALL cases: missing header, wrong value, or unconfigured secret.
    Never returns 422.
    """
    configured_secret = settings.internal_trigger_secret
    if not configured_secret:
        logfire.error("internal_trigger_secret_not_configured")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Internal trigger secret not configured",
        )
    if not hmac.compare_digest((x_internal_trigger_secret or "").encode(), configured_secret.encode()):
        logfire.error("internal_trigger_secret_mismatch")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid internal trigger secret",
        )
