"""#259: a second generate for the same level is a 409, even when the count check is raced past."""
from datetime import date

import pytest
from sqlmodel import select

from app.modules.academics.models import CourseSession
from app.modules.academics.schemas.session_schemas import GenerateLevelSessionsInput
from app.modules.academics.services import session_service as svc_mod
from app.modules.academics.services.session_service import SessionService
from app.shared.exceptions import BusinessRuleError, ConflictError
from app.testing.db_helpers import create_test_course, create_test_group, create_test_group_level


def _setup(uow):
    s = uow.session
    course = create_test_course(s)
    group = create_test_group(s, course.id, default_day="Monday")
    create_test_group_level(s, group.id, 1, course.id)
    return group, GenerateLevelSessionsInput(group_id=group.id, level_number=1, start_date=date(2026, 6, 1))


def test_second_generate_is_refused(uow):
    group, data = _setup(uow)
    first = SessionService(uow).generate_level_sessions(data)

    with pytest.raises(BusinessRuleError, match="already has"):
        SessionService(uow).generate_level_sessions(data)

    rows = uow.session.exec(select(CourseSession).where(CourseSession.group_id == group.id)).all()
    assert len(rows) == len(first)


def test_raced_generate_hits_the_index_and_maps_to_conflict(uow, monkeypatch):
    _group, data = _setup(uow)
    SessionService(uow).generate_level_sessions(data)
    # Simulate the race: the second request counted before the first one committed.
    monkeypatch.setattr(svc_mod.repo, "count_sessions", lambda *a, **k: 0)

    with pytest.raises(ConflictError):
        SessionService(uow).generate_level_sessions(data)


def test_generate_tags_sessions_with_the_requested_level(uow):
    group, _ = _setup(uow)
    create_test_group_level(uow.session, group.id, 2, group.course_id)
    data = GenerateLevelSessionsInput(group_id=group.id, level_number=2, start_date=date(2026, 6, 1))

    made = SessionService(uow).generate_level_sessions(data)

    assert made and {c.level_number for c in made} == {2}
