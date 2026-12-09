"""Authenticated internal trigger for recurring-task spawning.

Supabase pg_cron + pg_net call this daily (setup in db/cron/). Guarded by the
X-Internal-Trigger-Secret header; spawning is idempotent per Cairo day.
"""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.api.deps import verify_internal_trigger_secret
from app.api.schemas.common import ApiResponse
from app.modules.tasks import TaskService, TaskSpawnResult
from app.modules.tasks.api.deps import get_task_service
from app.shared.datetime_utils import cairo_today

router = APIRouter(
    prefix="/internal/tasks",
    tags=["Internal — Scheduled Jobs"],
    dependencies=[Depends(verify_internal_trigger_secret)],
)


@router.post("/spawn", response_model=ApiResponse[TaskSpawnResult], summary="Spawn recurring tasks")
def spawn_recurring_tasks(
    target_date: Optional[date] = Query(None, description="Day to spawn for (defaults to today in Cairo)"),
    service: TaskService = Depends(get_task_service),
):
    """Create today's child tasks from active recurring templates."""
    day = target_date or cairo_today()
    spawned = service.spawn_recurring_tasks(day)
    return ApiResponse(data=TaskSpawnResult(target_date=day, spawned=spawned))
