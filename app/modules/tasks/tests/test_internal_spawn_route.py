"""POST /api/v1/internal/tasks/spawn: secret guard + idempotent spawn (#291)."""
import uuid

import pytest

from app.core.config import settings
from app.modules.tasks import Task

URL = "/api/v1/internal/tasks/spawn"
SECRET = "test-secret-291"
DAY = "2031-03-05"


@pytest.fixture
def secret(monkeypatch):
    monkeypatch.setattr(settings, "internal_trigger_secret", SECRET)


def _headers(value=SECRET):
    return {"X-Internal-Trigger-Secret": value}


def test_missing_secret_is_401(client_with_uow, secret):
    assert client_with_uow.post(URL, params={"target_date": DAY}).status_code == 401


def test_wrong_secret_is_401(client_with_uow, secret):
    r = client_with_uow.post(URL, params={"target_date": DAY}, headers=_headers("nope"))
    assert r.status_code == 401


def test_spawn_creates_children_then_is_idempotent(client_with_uow, uow, secret):
    uow._session.add(
        Task(
            title=f"Daily template {uuid.uuid4().hex[:8]}",
            is_recurring=True,
            recurrence_pattern="daily",
        )
    )
    uow.flush()

    first = client_with_uow.post(URL, params={"target_date": DAY}, headers=_headers())
    assert first.status_code == 200
    data = first.json()["data"]
    assert data["target_date"] == DAY
    assert data["spawned"] >= 1

    second = client_with_uow.post(URL, params={"target_date": DAY}, headers=_headers())
    assert second.status_code == 200
    assert second.json()["data"]["spawned"] == 0
