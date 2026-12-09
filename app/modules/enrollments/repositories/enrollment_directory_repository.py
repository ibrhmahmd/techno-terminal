from decimal import Decimal
from typing import Sequence
from sqlalchemy import text, tuple_
from sqlmodel import Session, select
from app.modules.academics.models import GroupLevel
from app.modules.enrollments.models.enrollment_models import Enrollment
from app.modules.enrollments.schemas.enrollment_directory_schemas import (
    EnrollmentAttendanceSummaryDTO,
    EnrollmentBalanceDTO,
    GroupDisplayNamesDTO,
    GroupDisplayNamesEntryDTO,
)


class EnrollmentDirectoryRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_enrollments(
        self,
        group_id: int | None = None,
        level_number: int | None = None,
        status: str | None = "active",
    ) -> Sequence[Enrollment]:
        stmt = select(Enrollment)
        if group_id is not None:
            stmt = stmt.where(Enrollment.group_id == group_id)
        if level_number is not None:
            stmt = stmt.where(Enrollment.level_number == level_number)
        if status is not None:
            stmt = stmt.where(Enrollment.status == status)
        return self._session.exec(stmt).all()

    def get_enrollments_by_student(self, student_id: int) -> list[Enrollment]:
        stmt = select(Enrollment).where(Enrollment.student_id == student_id)
        return list(self._session.exec(stmt).all())

    def get_group_display_names(self, group_id: int) -> GroupDisplayNamesDTO:
        """Group, course and instructor names for a group (all None if unknown)."""
        rows = self.get_group_display_names_for([group_id])
        return (
            GroupDisplayNamesDTO(**rows[0].model_dump(exclude={"group_id"}))
            if rows
            else GroupDisplayNamesDTO()
        )

    def get_group_display_names_for(
        self, group_ids: Sequence[int]
    ) -> list[GroupDisplayNamesEntryDTO]:
        """Group, course and instructor names for each known group id."""
        rows = self._session.execute(
            text("""
                SELECT g.id AS group_id, g.name AS group_name, c.name AS course_name,
                       e.full_name AS instructor_name
                FROM groups g
                LEFT JOIN courses c ON c.id = g.course_id
                LEFT JOIN employees e ON e.id = g.instructor_id AND e.deleted_at IS NULL
                WHERE g.id = ANY(:group_ids)
            """),
            {"group_ids": list(group_ids)},
        ).mappings().all()
        return [GroupDisplayNamesEntryDTO(**row) for row in rows]

    def get_group_levels_sessions_planned(
        self, group_levels: Sequence[tuple[int, int]]
    ) -> list[GroupLevel]:
        """group_levels rows matching any (group_id, level_number) pair."""
        if not group_levels:
            return []
        stmt = select(GroupLevel).where(
            tuple_(GroupLevel.group_id, GroupLevel.level_number).in_(list(group_levels))
        )
        return list(self._session.exec(stmt).all())

    def get_enrollment_balance(
        self, enrollment_id: int
    ) -> EnrollmentBalanceDTO | None:
        """Read the v_enrollment_balance view (moved from finance repository)."""
        rows = self.get_enrollment_balances([enrollment_id])
        return rows[0] if rows else None

    def get_enrollment_balances(
        self, enrollment_ids: Sequence[int]
    ) -> list[EnrollmentBalanceDTO]:
        """v_enrollment_balance rows for each id that has one."""
        stmt = text("""
            SELECT
                enrollment_id,
                student_id,
                group_id,
                level_number,
                amount_due,
                discount_applied,
                total_paid as amount_paid,
                balance,
                payment_status as status
            FROM v_enrollment_balance
            WHERE enrollment_id = ANY(:eids)
        """)
        rows = self._session.execute(stmt, {"eids": list(enrollment_ids)}).all()
        return [
            EnrollmentBalanceDTO(
                enrollment_id=row.enrollment_id,
                student_id=row.student_id,
                group_id=row.group_id,
                level_number=row.level_number,
                amount_due=Decimal(str(row.amount_due or 0)),
                discount_applied=Decimal(str(row.discount_applied or 0)),
                amount_paid=Decimal(str(row.amount_paid or 0)),
                total_refunded=Decimal("0"),
                balance=Decimal(str(row.balance or 0)),
                status=row.status or "unknown",
            )
            for row in rows
        ]

    def get_enrollment_attendances(
        self, enrollment_ids: Sequence[int]
    ) -> list[EnrollmentAttendanceSummaryDTO]:
        """v_enrollment_attendance rows for each id that has attendance."""
        stmt = text("""
            SELECT enrollment_id, sessions_attended, sessions_missed
            FROM v_enrollment_attendance
            WHERE enrollment_id = ANY(:enrollment_ids)
        """)
        rows = self._session.execute(
            stmt, {"enrollment_ids": list(enrollment_ids)}
        ).all()
        return [EnrollmentAttendanceSummaryDTO(**row._mapping) for row in rows]
