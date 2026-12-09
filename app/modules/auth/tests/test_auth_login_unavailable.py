"""Login when Supabase Auth is down or slow answers 503, not 401 (#312)."""
import secrets
from types import SimpleNamespace

import httpx
import pytest
from supabase_auth.errors import AuthApiError, AuthRetryableError

import app.modules.auth.api.auth_router as auth_router
from app.modules.auth.services.auth_service import AuthService

BODY = {"email": "someone@example.com", "password": secrets.token_urlsafe(16)}


@pytest.fixture
def failures(monkeypatch):
    calls = []
    monkeypatch.setattr(AuthService, "record_login_failure", lambda self, **kw: calls.append(kw))
    return calls


class _FailingAuth:
    def __init__(self, exc):
        self.exc = exc

    def sign_in_with_password(self, _credentials):
        raise self.exc


def _supabase_raising(monkeypatch, exc):
    fake = SimpleNamespace(auth=_FailingAuth(exc))
    monkeypatch.setattr(auth_router, "get_supabase_anon", lambda: fake)


@pytest.mark.parametrize(
    "exc",
    [httpx.ReadTimeout("The read operation timed out"), AuthRetryableError("Gateway timeout", 504)],
    ids=["read-timeout", "retryable-504"],
)
def test_supabase_unavailable_is_503_without_a_failure_record(client_with_uow, monkeypatch, failures, exc):
    _supabase_raising(monkeypatch, exc)

    r = client_with_uow.post("/api/v1/auth/login", json=BODY)

    assert r.status_code == 503
    assert r.json()["error"] == "ServiceUnavailableError"
    assert "try again" in r.json()["message"]
    assert r.headers["Retry-After"] == "60"
    assert failures == []


def test_wrong_password_is_still_401_with_a_failure_record(client_with_uow, monkeypatch, failures):
    _supabase_raising(monkeypatch, AuthApiError("Invalid login credentials", 400, "invalid_credentials"))

    r = client_with_uow.post("/api/v1/auth/login", json=BODY)

    assert r.status_code == 401
    assert len(failures) == 1 and failures[0]["reason"] == "invalid_credentials"
