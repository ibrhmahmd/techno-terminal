"""apply_update_audit skips unchanged rows so no UPDATE is written (#294)."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import event

from app.modules.academics.models import Course
from app.shared.audit_utils import apply_update_audit

OLD = datetime(2020, 1, 1, tzinfo=timezone.utc)


def test_unchanged_save_writes_nothing_and_changed_save_bumps(uow):
    session = uow.session
    course = Course(name=f"audit-{uuid.uuid4()}", price_per_level=100, updated_at=OLD)
    session.add(course)
    session.flush()

    updates = []

    @event.listens_for(session.connection(), "before_cursor_execute")
    def _spy(conn, cursor, statement, *args):
        if statement.lstrip().upper().startswith("UPDATE COURSES"):
            updates.append(statement)

    course.name = course.name  # same value: not a real change
    apply_update_audit(course)
    session.flush()
    assert course.updated_at == OLD
    assert updates == []

    course.notes = "changed"
    apply_update_audit(course)
    session.flush()
    assert course.updated_at > OLD
    assert len(updates) == 1


def test_transient_object_is_stamped():
    course = Course(name="t", price_per_level=1)
    apply_update_audit(course)
    assert course.updated_at is not None
