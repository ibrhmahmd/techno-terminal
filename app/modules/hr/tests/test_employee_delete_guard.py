"""#287: employee delete guard and live lookups that hide a deleted employee/student."""
import pytest

from app.modules.academics.repositories import group_directory_repository as gdir
from app.modules.auth.models.auth_models import User
from app.modules.crm.models import Student
from app.modules.enrollments.repositories.enrollment_directory_repository import (
    EnrollmentDirectoryRepository,
)
from app.modules.enrollments.services.enrollment_directory_service import (
    EnrollmentDirectoryService,
)
from app.modules.hr.models import Employee
from app.modules.hr.schemas import UpdateEmployeeDTO
from app.modules.hr.services.employee_crud_service import EmployeeCrudService
from app.modules.tasks.schemas.task_schemas import CreateTaskInput
from app.modules.tasks.services.task_service import TaskService
from app.shared.datetime_utils import utc_now
from app.shared.exceptions import BusinessRuleError, NotFoundError
from app.testing.db_helpers import (
    create_test_course,
    create_test_employee,
    create_test_group,
    create_test_student,
)


def _delete(session, emp):
    emp.deleted_at = utc_now()
    session.add(emp)
    session.flush()


def test_delete_refused_while_instructor_of_active_group(uow):
    s = uow.session
    emp = create_test_employee(s)
    course = create_test_course(s)
    create_test_group(s, course.id, instructor_id=emp.id)
    create_test_group(s, course.id, instructor_id=emp.id)

    with pytest.raises(BusinessRuleError, match="2 active group"):
        EmployeeCrudService(uow).delete_employee(emp.id, actor_user_id=1)

    s.expire_all()
    assert s.get(Employee, emp.id).deleted_at is None


def test_delete_allowed_when_only_inactive_groups(uow):
    s = uow.session
    emp = create_test_employee(s)
    course = create_test_course(s)
    create_test_group(s, course.id, instructor_id=emp.id, status="inactive")

    EmployeeCrudService(uow).delete_employee(emp.id, actor_user_id=None)

    s.expire_all()
    assert s.get(Employee, emp.id).deleted_at is not None


def test_deactivate_is_not_guarded(uow):
    s = uow.session
    emp = create_test_employee(s)
    course = create_test_course(s)
    create_test_group(s, course.id, instructor_id=emp.id)

    out = EmployeeCrudService(uow).update(emp.id, UpdateEmployeeDTO(is_active=False))

    assert out.is_active is False


def test_student_enrollments_404_for_deleted_student(uow):
    s = uow.session
    student = create_test_student(s)
    student.deleted_at = utc_now()
    s.add(student)
    s.flush()

    with pytest.raises(NotFoundError):
        EnrollmentDirectoryService(uow).get_student_enrollments(student.id)


def test_group_directory_shows_no_instructor_for_deleted_employee(uow):
    s = uow.session
    emp = create_test_employee(s)
    course = create_test_course(s)
    group = create_test_group(s, course.id, instructor_id=emp.id)

    live = gdir.get_enriched_group_by_id(s, group.id)
    assert live.instructor_id == emp.id and live.instructor_name == emp.full_name

    _delete(s, emp)
    one = gdir.get_enriched_group_by_id(s, group.id)
    assert one.instructor_id is None and one.instructor_name == "Unassigned"
    listed = next(g for g in gdir.get_enriched_groups(s) if g.id == group.id)
    assert listed.instructor_id is None and listed.instructor_name == "Unassigned"


def test_enrollment_display_names_hide_deleted_instructor(uow):
    s = uow.session
    emp = create_test_employee(s)
    course = create_test_course(s)
    group = create_test_group(s, course.id, instructor_id=emp.id)
    repo = EnrollmentDirectoryRepository(s)
    assert repo.get_group_display_names(group.id).instructor_name == emp.full_name

    _delete(s, emp)
    assert repo.get_group_display_names(group.id).instructor_name is None


def test_task_cannot_be_assigned_to_deleted_employee(uow):
    s = uow.session
    emp = create_test_employee(s)
    _delete(s, emp)
    admin = User(username="adm-287@staff.test", role="admin")

    with pytest.raises(NotFoundError):
        TaskService(uow).create_task(CreateTaskInput(title="t", assigned_to=emp.id), admin)
