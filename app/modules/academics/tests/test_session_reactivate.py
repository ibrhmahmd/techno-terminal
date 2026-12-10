"""#244: cancel/reactivate drop the cancelled attendance rows and reactivate deletes exactly the linked replacement."""
from datetime import date

import pytest
from sqlmodel import select

from app.modules.academics.models import CourseSession
from app.modules.academics.schemas.session_schemas import AddExtraSessionInput
from app.modules.academics.services.session_service import SessionService
from app.modules.attendance.models.attendance_models import Attendance
from app.shared.exceptions import BusinessRuleError
from app.testing.db_helpers import (
    create_student_with_enrollment, create_test_attendance, create_test_course,
    create_test_group, create_test_group_level, create_test_session,
)


def _setup(uow, sessions=3):
    s = uow.session
    course = create_test_course(s)
    group = create_test_group(s, course.id)
    gl = create_test_group_level(s, group.id, 1, course.id)
    rows = [
        create_test_session(s, group.id, session_number=n, group_level_id=gl.id)
        for n in range(1, sessions + 1)
    ]
    return group, rows


def _numbers(uow, group_id):
    rows = uow.session.exec(
        select(CourseSession).where(CourseSession.group_id == group_id, CourseSession.status != "cancelled")
    ).all()
    return sorted(r.session_number for r in rows)


def test_cancel_marks_rows_cancelled_and_reactivate_returns_session_to_unmarked(uow):
    group, (s1, *_rest) = _setup(uow)
    _, st_a, en_a = create_student_with_enrollment(uow.session, group.id)
    _, st_b, en_b = create_student_with_enrollment(uow.session, group.id)
    a = create_test_attendance(uow.session, st_a.id, s1.id, en_a.id, "present")
    b = create_test_attendance(uow.session, st_b.id, s1.id, en_b.id, "absent")
    svc = SessionService(uow)

    svc.cancel_session(s1.id)
    for att in (a, b):
        uow.session.refresh(att)
        assert att.status == "cancelled"

    svc.reactivate_session(s1.id)
    assert uow.session.exec(select(Attendance).where(Attendance.session_id == s1.id)).all() == []


def test_reactivate_keeps_non_cancelled_rows(uow):
    group, (s1, *_rest) = _setup(uow)
    _, st, en = create_student_with_enrollment(uow.session, group.id)
    svc = SessionService(uow)
    svc.cancel_session(s1.id)
    kept = create_test_attendance(uow.session, st.id, s1.id, en.id, "absent")  # marked after cancelling

    svc.reactivate_session(s1.id)

    uow.session.refresh(kept)
    assert kept.status == "absent"


def test_reactivate_deletes_the_linked_replacement_not_a_later_extra_session(uow):
    group, (s1, *_rest) = _setup(uow)
    svc = SessionService(uow)
    cancelled = svc.cancel_session(s1.id)
    replacement_id = cancelled.replacement_session_id
    assert replacement_id is not None
    extra = svc.add_extra_session(
        AddExtraSessionInput(group_id=group.id, level_number=1, extra_date=date(2031, 1, 6))
    )
    assert extra.session_number == 4

    result = svc.reactivate_session(s1.id)

    assert result.replacement_removed is True
    assert result.session.replacement_session_id is None
    assert uow.session.get(CourseSession, replacement_id) is None
    assert uow.session.get(CourseSession, extra.id) is not None
    assert _numbers(uow, group.id) == [1, 2, 3, 4]


def test_replacement_with_attendance_refuses_and_deletes_nothing(uow):
    group, (s1, *_rest) = _setup(uow)
    _, st, en = create_student_with_enrollment(uow.session, group.id)
    svc = SessionService(uow)
    replacement_id = svc.cancel_session(s1.id).replacement_session_id
    create_test_attendance(uow.session, st.id, replacement_id, en.id, "present")

    with pytest.raises(BusinessRuleError, match="already has attendance"):
        svc.reactivate_session(s1.id)

    uow.session.rollback()
    assert uow.session.get(CourseSession, replacement_id) is not None
    assert uow.session.get(CourseSession, s1.id).status == "cancelled"
    assert len(uow.session.exec(select(Attendance).where(Attendance.session_id == replacement_id)).all()) == 1


def test_legacy_cancelled_session_without_link_keeps_every_session(uow):
    group, (s1, *_rest) = _setup(uow)
    svc = SessionService(uow)
    cancelled = svc.cancel_session(s1.id)
    cancelled.replacement_session_id = None  # as if cancelled before the column existed
    uow.session.add(cancelled)
    uow.session.commit()

    result = svc.reactivate_session(s1.id)

    assert result.replacement_removed is False
    assert result.session.status == "scheduled"
    assert _numbers(uow, group.id) == [1, 2, 3, 4]
