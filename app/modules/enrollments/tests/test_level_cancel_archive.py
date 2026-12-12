"""#57: cancelling a level archives it — nothing deleted, nothing left looking live."""
from datetime import timedelta

from sqlmodel import select

from app.modules.academics import ProgressLevelDTO
from app.modules.academics.models import CourseSession, Group
from app.modules.academics.models.group_level_models import GroupLevel
from app.modules.crm.models import Student
from app.modules.crm.models.activity_models import StudentActivityLog
from app.modules.enrollments.models.enrollment_models import Enrollment
from app.modules.enrollments.services.enrollment_lifecycle_service import EnrollmentLifecycleService
from app.shared.datetime_utils import cairo_today
from app.testing.db_helpers import (
    create_test_course,
    create_test_employee,
    create_test_enrollment,
    create_test_group,
    create_test_group_level,
    create_test_session,
    create_test_student,
)


def _get(session, model, id_):
    session.expire_all()
    return session.get(model, id_)


def _two_levels(session, prev_status="completed"):
    course_a = create_test_course(session, sessions_per_level=2)
    course_b = create_test_course(session, sessions_per_level=2)
    instr_a = create_test_employee(session)
    instr_b = create_test_employee(session)
    group = create_test_group(session, course_b.id, instructor_id=instr_b.id, level_number=2)
    l1 = create_test_group_level(session, group.id, 1, course_a.id, instructor_id=instr_a.id, status=prev_status)
    l2 = create_test_group_level(session, group.id, 2, course_b.id, instructor_id=instr_b.id)
    return group, l1, l2, course_a, instr_a


def test_cancel_current_level_archives_it(uow):
    s = uow.session
    group, l1, l2, course_a, instr_a = _two_levels(s)
    moved = create_test_student(s)
    create_test_enrollment(s, moved.id, group.id, 1, status="completed")
    enr = create_test_enrollment(s, moved.id, group.id, 2, amount_due=500.0, discount_applied=50.0)
    left = create_test_student(s)  # dropped out of L2 before the cancel: not reopened
    left_l1 = create_test_enrollment(s, left.id, group.id, 1, status="completed")
    create_test_enrollment(s, left.id, group.id, 2, status="dropped")
    done = create_test_session(s, group.id, 2, 1, status="completed", group_level_id=l2.id)
    future = create_test_session(s, group.id, 2, 2, group_level_id=l2.id)

    result = EnrollmentLifecycleService(uow).cancel_group_level(group.id, 2, "wrong course")

    assert result.status == "cancelled" and result.previous_level_number == 1
    assert _get(s, GroupLevel, l2.id).status == "cancelled"
    assert _get(s, GroupLevel, l1.id).status == "active"
    assert _get(s, CourseSession, done.id).status == "completed"
    assert _get(s, CourseSession, future.id).status == "cancelled"

    dropped = _get(s, Enrollment, enr.id)
    assert (dropped.status, dropped.amount_due, dropped.discount_applied) == ("dropped", 0, 0)
    meta = dropped.enrollment_metadata
    assert meta["cancelled_level"] is True
    assert (meta["original_amount_due"], meta["original_discount"]) == (500.0, 50.0)
    assert meta["cancelled_at"]

    reopened = s.exec(select(Enrollment).where(
        Enrollment.student_id == moved.id, Enrollment.group_id == group.id, Enrollment.level_number == 1,
    )).one()
    assert reopened.status == "active"
    assert _get(s, Enrollment, left_l1.id).status == "completed"

    g = _get(s, Group, group.id)
    assert (g.level_number, g.course_id, g.instructor_id, g.status) == (1, course_a.id, instr_a.id, "active")
    assert _get(s, Student, moved.id).status == "active"

    log = s.exec(select(StudentActivityLog).where(
        StudentActivityLog.student_id == moved.id,
        StudentActivityLog.activity_subtype == "level_cancelled",
    )).one()
    assert log.activity_type == "academic" and log.reference_id == enr.id


def test_cancel_reopens_previous_enrollment_when_previous_level_still_active(uow):
    s = uow.session
    group, l1, _l2, _c, _i = _two_levels(s, prev_status="active")
    st = create_test_student(s)
    prev = create_test_enrollment(s, st.id, group.id, 1, status="completed")
    create_test_enrollment(s, st.id, group.id, 2, amount_due=500.0)

    EnrollmentLifecycleService(uow).cancel_group_level(group.id, 2)

    assert _get(s, Enrollment, prev.id).status == "active"
    assert _get(s, GroupLevel, l1.id).status == "active"
    assert _get(s, Group, group.id).level_number == 1


def test_cancel_non_current_level_leaves_group_alone(uow):
    s = uow.session
    course = create_test_course(s)
    group = create_test_group(s, course.id, level_number=3)
    create_test_group_level(s, group.id, 2, course.id)
    create_test_group_level(s, group.id, 3, course.id)
    st = create_test_student(s)
    enr = create_test_enrollment(s, st.id, group.id, 2, amount_due=300.0)

    EnrollmentLifecycleService(uow).cancel_group_level(group.id, 2)

    assert _get(s, Group, group.id).level_number == 3
    assert _get(s, Enrollment, enr.id).status == "dropped"


def test_cancel_only_level_keeps_group_active_and_moves_orphans_to_waiting(uow):
    s = uow.session
    course = create_test_course(s)
    group = create_test_group(s, course.id, level_number=1)
    l1 = create_test_group_level(s, group.id, 1, course.id)
    orphan = create_test_student(s)
    busy = create_test_student(s)
    create_test_enrollment(s, orphan.id, group.id, 1, amount_due=400.0)
    create_test_enrollment(s, busy.id, group.id, 1, amount_due=400.0)
    other = create_test_group(s, course.id)
    create_test_enrollment(s, busy.id, other.id, 1)

    result = EnrollmentLifecycleService(uow).cancel_group_level(group.id, 1)

    assert result.previous_level_number is None
    assert _get(s, GroupLevel, l1.id).status == "cancelled"
    g = _get(s, Group, group.id)
    assert (g.status, g.level_number) == ("active", 1)
    assert _get(s, Student, orphan.id).status == "waiting"
    assert _get(s, Student, busy.id).status == "active"


def test_progression_after_cancel_skips_the_cancelled_number(uow):
    s = uow.session
    group, _l1, _l2, _c, _i = _two_levels(s)
    st = create_test_student(s)
    create_test_enrollment(s, st.id, group.id, 1, status="completed")
    create_test_enrollment(s, st.id, group.id, 2, amount_due=500.0)
    svc = EnrollmentLifecycleService(uow)
    svc.cancel_group_level(group.id, 2)

    res = svc.progress_group_level(ProgressLevelDTO(
        group_id=group.id, session_start_date=cairo_today() + timedelta(days=7),
    ))

    assert (res.old_level_number, res.new_level_number, res.enrollments_migrated) == (1, 3, 1)
    assert _get(s, Group, group.id).level_number == 3


def test_progression_after_cancelling_the_only_level(uow):
    s = uow.session
    course = create_test_course(s, sessions_per_level=2)
    group = create_test_group(s, course.id, level_number=1)
    create_test_group_level(s, group.id, 1, course.id)
    svc = EnrollmentLifecycleService(uow)
    svc.cancel_group_level(group.id, 1)

    res = svc.progress_group_level(ProgressLevelDTO(
        group_id=group.id, session_start_date=cairo_today() + timedelta(days=7),
    ))

    assert (res.new_level_number, res.sessions_created, res.enrollments_migrated) == (2, 2, 0)
