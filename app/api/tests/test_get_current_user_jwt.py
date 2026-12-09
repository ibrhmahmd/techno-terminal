"""get_current_user verifies Supabase JWTs locally against a JWKS (#292). No network."""
import time
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.api import deps
from app.core.config import settings
from app.shared.exceptions import ForbiddenError

ISS = f"{settings.supabase_url.rstrip('/')}/auth/v1"
KEY = ec.generate_private_key(ec.SECP256R1())
OTHER_KEY = ec.generate_private_key(ec.SECP256R1())


def _token(key=KEY, alg="ES256", **over):
    claims = {"sub": "uid-1", "aud": "authenticated", "iss": ISS, "exp": int(time.time()) + 300}
    claims.update(over)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, key, algorithm=alg)


def _creds(token):
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


@pytest.fixture(autouse=True)
def fake_jwks(monkeypatch):
    # The seam: hand back our public key instead of fetching the JWKS.
    client = SimpleNamespace(
        get_signing_key_from_jwt=lambda t: SimpleNamespace(key=KEY.public_key())
    )
    monkeypatch.setattr("app.core.jwt_verify._jwks_client", lambda: client)
    monkeypatch.setattr(settings, "auth_verify_mode", "local")


def _user(active=True):
    return SimpleNamespace(is_active=active)


def test_valid_token_returns_user():
    user = _user()
    with patch("app.modules.auth.lookup_user_by_supabase_uid", return_value=user) as lookup:
        assert deps.get_current_user(_creds(_token())) is user
    lookup.assert_called_once_with("uid-1")


@pytest.mark.parametrize(
    "token",
    [
        _token(exp=int(time.time()) - 10),
        _token(aud="other"),
        _token(iss="https://evil.example/auth/v1"),
        _token(key=OTHER_KEY),
        _token(sub=None),
        _token(key="shared-secret-shared-secret-shared-secret", alg="HS256"),
        jwt.encode({"sub": "uid-1", "aud": "authenticated", "iss": ISS, "exp": int(time.time()) + 300}, None, algorithm="none"),
        "not-a-jwt",
    ],
    ids=["expired", "aud", "iss", "bad-signature", "no-sub", "hs256", "alg-none", "garbage"],
)
def test_bad_token_is_401(token):
    # Non-JWKS tokens fall back to Supabase, which rejects them here.
    anon = MagicMock()
    anon.auth.get_user.side_effect = Exception("invalid JWT")
    with patch.object(deps, "get_supabase_anon", return_value=anon), patch(
        "app.modules.auth.lookup_user_by_supabase_uid"
    ) as lookup:
        with pytest.raises(HTTPException) as exc:
            deps.get_current_user(_creds(token))
    assert exc.value.status_code == 401
    assert exc.value.headers == {"WWW-Authenticate": "Bearer"}
    lookup.assert_not_called()


def test_unknown_user_is_401():
    with patch("app.modules.auth.lookup_user_by_supabase_uid", return_value=None):
        with pytest.raises(HTTPException) as exc:
            deps.get_current_user(_creds(_token()))
    assert exc.value.status_code == 401


def test_inactive_user_is_403():
    with patch("app.modules.auth.lookup_user_by_supabase_uid", return_value=_user(active=False)):
        with pytest.raises(ForbiddenError):
            deps.get_current_user(_creds(_token()))


def test_jwks_fetch_failure_is_401(monkeypatch):
    def boom(t):
        raise jwt.PyJWKClientConnectionError("down")

    monkeypatch.setattr(
        "app.core.jwt_verify._jwks_client", lambda: SimpleNamespace(get_signing_key_from_jwt=boom)
    )
    with pytest.raises(HTTPException) as exc:
        deps.get_current_user(_creds(_token()))
    assert exc.value.status_code == 401


def test_remote_mode_uses_supabase(monkeypatch):
    monkeypatch.setattr(settings, "auth_verify_mode", "remote")
    anon = MagicMock()
    anon.auth.get_user.return_value = SimpleNamespace(user=SimpleNamespace(id="uid-9"))
    user = _user()
    with patch.object(deps, "get_supabase_anon", return_value=anon), patch(
        "app.modules.auth.lookup_user_by_supabase_uid", return_value=user
    ) as lookup:
        # A token the local verifier would reject proves the remote path is used.
        assert deps.get_current_user(_creds("opaque")) is user
    anon.auth.get_user.assert_called_once_with("opaque")
    lookup.assert_called_once_with("uid-9")


def test_non_jwks_token_falls_back_to_supabase():
    hs = _token(key="shared-secret-shared-secret-shared-secret", alg="HS256")
    anon = MagicMock()
    anon.auth.get_user.return_value = SimpleNamespace(user=SimpleNamespace(id="uid-7"))
    user = _user()
    with patch.object(deps, "get_supabase_anon", return_value=anon), patch(
        "app.modules.auth.lookup_user_by_supabase_uid", return_value=user
    ):
        assert deps.get_current_user(_creds(hs)) is user
    anon.auth.get_user.assert_called_once_with(hs)


def test_jwks_token_never_calls_supabase():
    with patch.object(deps, "get_supabase_anon") as anon, patch(
        "app.modules.auth.lookup_user_by_supabase_uid", return_value=_user()
    ):
        deps.get_current_user(_creds(_token()))
    anon.assert_not_called()
