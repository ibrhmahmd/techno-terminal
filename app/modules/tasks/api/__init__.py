"""Tasks HTTP layer (ADR-0002)."""

from app.modules.tasks.api.internal_router import router as internal_router
from app.modules.tasks.api.tasks_router import router

__all__ = ["router", "internal_router"]
