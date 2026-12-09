"""The lifespan starts only the task scheduler: the metrics collector was removed (Disk IO hotfix)."""
import asyncio
from pathlib import Path

from fastapi.testclient import TestClient

import app.modules.tasks.scheduler as task_scheduler
import app
from app.api.main import create_app


def test_observability_package_is_gone():
    assert not (Path(app.__file__).parent / "observability").exists()


def test_lifespan_starts_task_scheduler_only(monkeypatch):
    started = []

    async def fake_scheduler(make_service):
        started.append(make_service)
        await asyncio.Event().wait()

    monkeypatch.setattr(task_scheduler, "start_task_scheduler", fake_scheduler)
    with TestClient(create_app()):
        pass
    assert len(started) == 1
