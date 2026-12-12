"""#57: enrolments dropped by a level cancel are not churn."""
from app.modules.analytics.repositories.bi_repository import BiRepository
from app.modules.enrollments.services.enrollment_lifecycle_service import EnrollmentLifecycleService
from app.testing.db_helpers import (
    create_test_course,
    create_test_enrollment,
    create_test_group,
    create_test_group_level,
    create_test_student,
)


def test_retention_skips_enrollments_dropped_by_a_level_cancel(uow):
    s = uow.session
    course = create_test_course(s)
    group = create_test_group(s, course.id, level_number=1)
    create_test_group_level(s, group.id, 1, course.id)
    create_test_enrollment(s, create_test_student(s).id, group.id, 1, amount_due=400.0)
    create_test_enrollment(s, create_test_student(s).id, group.id, 1, status="dropped")

    EnrollmentLifecycleService(uow).cancel_group_level(group.id, 1)

    row = next(r for r in BiRepository(s).get_retention_metrics() if r.course_name == course.name)
    assert (row.dropped_count, row.total_enrollments) == (1, 2)
