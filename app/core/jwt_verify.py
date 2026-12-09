"""Local verification of Supabase access tokens against the project's JWKS (#292)."""
from functools import lru_cache

import jwt

from app.core.config import settings


ALGORITHMS = ["ES256", "RS256"]


class InvalidTokenError(Exception):
    """The token or its signing key could not be verified."""


@lru_cache(maxsize=1)
def _jwks_client() -> jwt.PyJWKClient:
    base = settings.supabase_url.rstrip("/")
    return jwt.PyJWKClient(f"{base}/auth/v1/.well-known/jwks.json", cache_keys=True, lifespan=3600, timeout=5)


def verify_supabase_jwt(token: str) -> str:
    """Return the token's ``sub``; raise InvalidTokenError on any failure."""
    try:
        key = _jwks_client().get_signing_key_from_jwt(token).key
        claims = jwt.decode(
            token,
            key,
            algorithms=ALGORITHMS,
            audience="authenticated",
            issuer=f"{settings.supabase_url.rstrip('/')}/auth/v1",
            options={"require": ["exp", "sub", "aud", "iss"]},
        )
    except (jwt.PyJWTError, OSError) as e:
        raise InvalidTokenError(type(e).__name__) from e
    return claims["sub"]


def signed_with_project_key(token: str) -> bool:
    """True when the token claims an asymmetric (JWKS) algorithm.

    Tokens signed otherwise (a legacy HS256 project secret, ``alg: none``,
    garbage) are not trusted locally; the caller asks Supabase instead.
    """
    try:
        return jwt.get_unverified_header(token).get("alg") in ALGORITHMS
    except jwt.PyJWTError:
        return False
