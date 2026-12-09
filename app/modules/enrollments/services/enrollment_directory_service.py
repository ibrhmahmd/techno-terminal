from sqlmodel import select

from app.db.uow import UnitOfWork
from app.modules.academics.models.group_models import Group
from app.modules.crm.models import Student
from app.modules.enrollments.models.enrollment_models import Enrollment
from app.modules.enrollments.schemas.enrollment_schemas import EnrollmentDTO
from app.modules.enrollments.schemas.enrollment_directory_schemas import StudentEnrollmentSummaryDTO
from app.modules.enrollments.repositories.enrollment_directory_repository import (
    EnrollmentDirectoryRepository,
)
from app.shared.exceptions import NotFoundError


class EnrollmentDirectoryService:
    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow
        self._repo = EnrollmentDirectoryRepository(uow.session)

    def _require_student(self, student_id: int) -> None:
        student = self._uow.session.get(Student, student_id)
        if student is None or student.deleted_at is not None:
            raise NotFoundError(f"Student {student_id} not found.")

    def _require_group(self, group_id: int) -> None:
        if self._uow.session.get(Group, group_id) is None:
            raise NotFoundError(f"Group {group_id} not found.")

    def get_student_enrollments(self, student_id: int) -> list[EnrollmentDTO]:
        self._require_student(student_id)
        enrollments = self._repo.get_enrollments_by_student(student_id)
        names_by_group = {
            n.group_id: n
            for n in self._repo.get_group_display_names_for(
                list({e.group_id for e in enrollments})
            )
        }
        balances = {
            b.enrollment_id: b
            for b in self._repo.get_enrollment_balances([e.id for e in enrollments])
        }
        result = []
        for enrollment in enrollments:
            names = names_by_group.get(enrollment.group_id)
            dto = EnrollmentDTO.model_validate(enrollment)
            if names:
                dto = dto.model_copy(update={
                    "group_name": names.group_name,
                    "course_name": names.course_name,
                    "instructor_name": names.instructor_name,
                })
            balance_info = balances.get(enrollment.id)
            if balance_info:
                dto.payment_status = balance_info.status
                dto.amount_remaining = max(0.0, -float(balance_info.balance))
            result.append(dto)
        return result

    def get_enrollments_summary_by_group(
        self, group_id: int, level_number: int | None = None
    ) -> list[StudentEnrollmentSummaryDTO]:
        self._require_group(group_id)
        session = self._uow.session

        stmt = select(Enrollment, Student).join(
            Student, Enrollment.student_id == Student.id
        ).where(Enrollment.group_id == group_id)

        if level_number:
            stmt = stmt.where(Enrollment.level_number == level_number)
        else:
            group = session.get(Group, group_id)
            if group:
                stmt = stmt.where(Enrollment.level_number == group.level_number)

        stmt = stmt.where(Enrollment.status != "dropped")
        results = session.exec(stmt).all()

        enrollment_ids = [enrollment.id for enrollment, _ in results]
        attended = {
            a.enrollment_id: a.sessions_attended
            for a in self._repo.get_enrollment_attendances(enrollment_ids)
        }
        balances = {
            b.enrollment_id: b for b in self._repo.get_enrollment_balances(enrollment_ids)
        }
        planned: dict[int, int] = {}
        for level in self._repo.get_group_levels_sessions_planned(
            [(group_id, ln) for ln in {e.level_number for e, _ in results}]
        ):
            planned.setdefault(level.level_number, level.sessions_planned)

        summary_list = []
        for enrollment, student in results:
            sessions_total = planned.get(enrollment.level_number, 0)

            balance_info = balances.get(enrollment.id)
            payment_status = balance_info.status if balance_info else 'not_paid'
            amount_remaining = max(0.0, -float(balance_info.balance)) if balance_info else 0.0

            amount_due = float(enrollment.amount_due or 0)
            discount = float(enrollment.discount_applied or 0)

            summary = StudentEnrollmentSummaryDTO(
                student_id=student.id,
                student_name=student.full_name or "Unknown",
                enrollment_id=enrollment.id,
                level_number=enrollment.level_number,
                status=enrollment.status,
                sessions_attended=attended.get(enrollment.id, 0),
                sessions_total=sessions_total,
                payment_status=payment_status,
                amount_remaining=amount_remaining,
                amount_due=amount_due,
                discount_applied=discount,
            )
            summary_list.append(summary)

        return summary_list
