from typing import Optional, Tuple, List
from sqlmodel import Session, select, func, delete
from sqlalchemy import or_, text
from datetime import datetime, timedelta
from decimal import Decimal

from app.modules.crm.schemas import StudentBalanceSummaryDTO, StudentSummaryDTO
from app.modules.crm.validators.student_validator import StudentValidator
from app.modules.crm.schemas.student_details import SiblingInfo
from app.modules.crm.models import Student, StudentStatus, StudentParent, Parent
from app.shared.datetime_utils import cairo_today, utc_now

class StudentRepository:
    """
    Repository for student data access with soft-delete support.
    Session is injected via constructor — never acquired internally.
    Never calls session.commit(). Only flush().
    """
    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, student: Student) -> Student:
        self._session.add(student)
        self._session.flush()
        return student

    def get_by_id(self, student_id: int, include_deleted: bool = False) -> Optional[Student]:
        """Get student by ID with option to include soft-deleted records."""
        student = self._session.get(Student, student_id)
        if student and not include_deleted and student.deleted_at is not None:
            return None
        return student

    def get_by_name_and_dob(self, full_name: str, dob: datetime) -> Optional[Student]:
        """Find an active (non-deleted) student by exact name (case-insensitive) and date of birth."""
        stmt = select(Student).where(
            func.lower(Student.full_name) == func.lower(full_name),
            Student.date_of_birth == dob,
            Student.deleted_at.is_(None)
        )
        return self._session.exec(stmt).first()

    def get_all(self, skip: int, limit: int, include_deleted: bool = False) -> list[Student]:
        """Get all students with optional inclusion of soft-deleted records."""
        stmt = select(Student)
        if not include_deleted:
            stmt = stmt.where(Student.deleted_at.is_(None))
        stmt = stmt.offset(skip).limit(limit)
        return list(self._session.exec(stmt).all())
    
    def get_deleted(self, limit: int = 100, offset: int = 0) -> List[StudentSummaryDTO]:
        """Soft-deleted students for admin recovery, newest deletion first.

        ``current_group_name`` is the group of the student's last enrollment;
        ``has_unpaid_balance`` is true when an active enrollment still owes money.
        """
        rows = self._session.exec(
            text("""
                SELECT s.id, s.full_name, s.phone, s.gender, s.status, s.date_of_birth,
                       last_e.group_id AS current_group_id,
                       g.name AS current_group_name,
                       EXISTS (
                           SELECT 1 FROM v_unpaid_enrollments vue WHERE vue.student_id = s.id
                       ) AS has_unpaid_balance
                FROM students s
                LEFT JOIN LATERAL (
                    SELECT e.group_id FROM enrollments e
                    WHERE e.student_id = s.id
                    ORDER BY e.id DESC LIMIT 1
                ) last_e ON TRUE
                LEFT JOIN groups g ON g.id = last_e.group_id
                WHERE s.deleted_at IS NOT NULL
                ORDER BY s.deleted_at DESC, s.id DESC
                OFFSET :offset LIMIT :limit
            """),
            params={"offset": offset, "limit": limit},
        ).mappings()
        return [
            StudentSummaryDTO(
                **{**row, "status": str(row["status"])},
                age=StudentValidator.compute_age(row["date_of_birth"]),
            )
            for row in rows
        ]

    def search(self, query: str) -> list[Student]:
        term = f"%{query}%"
        return list(self._session.exec(
            select(Student).where(
                or_(Student.full_name.ilike(term), Student.phone.ilike(term))
            ).limit(50)
        ).all())

    def update_status(self, student_id: int, new_status: StudentStatus,
                      user_id: Optional[int], notes: Optional[str]) -> Optional[Student]:
        student = self._session.get(Student, student_id)
        if not student:
            return None
        
        student.status = new_status
        if notes:
            student.waiting_notes = notes
        
        self._session.add(student)
        self._session.flush()
        return student

    def set_waiting_priority(self, student_id: int, priority: int) -> Optional[Student]:
        student = self._session.get(Student, student_id)
        if not student or student.status != StudentStatus.WAITING:
            return None
        student.waiting_priority = priority
        self._session.add(student)
        self._session.flush()
        return student

    def soft_delete_student(self, student_id: int, deleted_by: int) -> bool:
        """Soft deletes a student. Their payments stay live: the cash was received (#175)."""
        student = self._session.get(Student, student_id)
        if not student or student.deleted_at is not None:
            return False

        student.deleted_at = utc_now()
        student.deleted_by = deleted_by
        self._session.add(student)
        self._session.flush()
        return True

    def restore_student(self, student_id: int) -> bool:
        """Restores a soft-deleted student, plus payments voided by the legacy delete cascade."""
        from app.modules.finance.models.payment import Payment

        student = self._session.get(Student, student_id)
        if not student or student.deleted_at is None:
            return False

        # The old cascade stamped each payment with its own utc_now() (#243), so match
        # the student's deleted_at within 1s and deleted_by; later/earlier voids stay voided.
        stmt = select(Payment).where(
            Payment.student_id == student_id,
            Payment.deleted_at >= student.deleted_at - timedelta(seconds=1),
            Payment.deleted_at <= student.deleted_at + timedelta(seconds=1),
            Payment.deleted_by.is_not_distinct_from(student.deleted_by),
        )
        for payment in self._session.exec(stmt).all():
            payment.deleted_at = None
            payment.deleted_by = None
            self._session.add(payment)

        student.deleted_at = None
        student.deleted_by = None
        self._session.add(student)
        self._session.flush()
        return True

    def hard_delete(self, student_id: int) -> bool:
        """
        Permanently deletes a student and all related data.
        Admin-only operation - cannot be undone.
        """
        from sqlalchemy import text
        student = self._session.get(Student, student_id)
        if not student:
            return False
        
        # 1. Delete student_activity_log records
        self._session.execute(
            text("DELETE FROM student_activity_log WHERE student_id = :student_id"),
            {"student_id": student_id}
        )
        
        # 2. Delete attendance records
        self._session.execute(
            text("DELETE FROM attendance WHERE student_id = :student_id"),
            {"student_id": student_id}
        )
        
        # 3. Delete payments records (before team_members: payments.team_member_id has no ON DELETE rule)
        self._session.execute(
            text("DELETE FROM payments WHERE student_id = :student_id"),
            {"student_id": student_id}
        )
        
        # 4. Delete team_members records
        self._session.execute(
            text("DELETE FROM team_members WHERE student_id = :student_id"),
            {"student_id": student_id}
        )
        
        # 5. Delete enrollment_level_history records
        self._session.execute(
            text("DELETE FROM enrollment_level_history WHERE student_id = :student_id"),
            {"student_id": student_id}
        )
        
        # 6. Delete enrollments records
        self._session.execute(
            text("DELETE FROM enrollments WHERE student_id = :student_id"),
            {"student_id": student_id}
        )
        
        # 7. Delete student_parents junction records
        self._session.execute(
            text("DELETE FROM student_parents WHERE student_id = :student_id"),
            {"student_id": student_id}
        )
        
        # 8. Delete the student
        self._session.delete(student)
        self._session.flush()
        return True


    def get_student_balance_summary(self, student_id: int) -> StudentBalanceSummaryDTO:
        """
        Get total due, total discounts, total paid, net balance, enrollment count and unpaid enrollments
        for a specific student based on their active and completed enrollments and competition memberships.
        """
        from app.modules.enrollments.models.enrollment_models import Enrollment
        from app.modules.finance.models.payment import Payment
        from app.modules.competitions.models.team_models import TeamMember
        
        enrollments = self._session.exec(
            select(Enrollment)
            .where(Enrollment.student_id == student_id)
            .where(Enrollment.status.in_(['active', 'completed']))
        ).all()
        
        team_memberships = self._session.exec(
            select(TeamMember).where(TeamMember.student_id == student_id)
        ).all()
        
        total_due = Decimal('0.00')
        total_discounts = Decimal('0.00')
        total_paid = Decimal('0.00')
        unpaid_count = 0
        
        for enrollment in enrollments:
            due = Decimal(str(enrollment.amount_due or 0))
            discount = Decimal(str(enrollment.discount_applied or 0))
            result = self._session.exec(
                select(func.sum(Payment.amount))
                .where(Payment.enrollment_id == enrollment.id)
                .where(Payment.transaction_type == 'payment')
            ).first()
            paid = Decimal(str(result or 0)) if result is not None else Decimal('0.00')
            total_due += due
            total_discounts += discount
            total_paid += paid
            if (due - discount - paid) > 0:
                unpaid_count += 1
                
        for member in team_memberships:
            due = Decimal(str(member.amount_due or 0))
            paid = Decimal(str(member.amount_paid or 0))
            total_due += due
            total_paid += paid
            if (due - paid) > 0:
                unpaid_count += 1
                
        net_balance = float(total_paid - (total_due - total_discounts))
        return StudentBalanceSummaryDTO(
            total_due=float(total_due),
            total_discounts=float(total_discounts),
            total_paid=float(total_paid),
            net_balance=net_balance,
            enrollment_count=len(enrollments),
            unpaid_enrollments=unpaid_count
        )

    def get_student_siblings_with_details(self, student_id: int) -> list[SiblingInfo]:
        from app.modules.enrollments.models.enrollment_models import Enrollment
        parent_links = self._session.exec(
            select(StudentParent).where(StudentParent.student_id == student_id)
        ).all()
        if not parent_links:
            return []
        parent_ids = [link.parent_id for link in parent_links]
        sibling_links = self._session.exec(
            select(StudentParent, Student, Parent)
            .join(Student, StudentParent.student_id == Student.id)
            .join(Parent, StudentParent.parent_id == Parent.id)
            .where(StudentParent.parent_id.in_(parent_ids))
            .where(StudentParent.student_id != student_id)
        ).all()
        seen_ids = set()
        siblings_data = []
        for link, sibling, parent in sibling_links:
            if sibling.id in seen_ids:
                continue
            seen_ids.add(sibling.id)
            age = None
            if sibling.date_of_birth:
                today = cairo_today()
                dob = sibling.date_of_birth
                age = today.year - dob.year
                if (today.month, today.day) < (dob.month, dob.day):
                    age -= 1
            enrollment_count = self._session.exec(
                select(func.count(Enrollment.id))
                .where(Enrollment.student_id == sibling.id)
                .where(Enrollment.status == 'active')
            ).one()
            siblings_data.append(SiblingInfo(
                student_id=sibling.id,
                full_name=sibling.full_name,
                age=age,
                gender=sibling.gender,
                status=str(sibling.status) if sibling.status else "active",
                parent_id=parent.id,
                parent_name=parent.full_name,
                enrollments_count=enrollment_count,
            ))
        return siblings_data

    def get_student_attendance_summary(self, student_id: int):
        """
        Get attendance for a student grouped by enrollment.
        Returns list of CRM-owned DTOs with all session dates per group+level.
        Reads Attendance model directly per ADR-0004.
        """
        from app.modules.crm.schemas.attendance_dtos import (
            SessionAttendanceRecord,
            StudentEnrollmentAttendanceDTO,
        )
        import json

        stmt = text("""
            SELECT
                e.id as enrollment_id,
                g.id as group_id,
                g.name as group_name,
                c.name as course_name,
                e.level_number,
                COUNT(*) FILTER (WHERE a.status IN ('present', 'late')) as present_count,
                COUNT(*) FILTER (WHERE a.status = 'absent') as absent_count,
                COALESCE(
                    json_agg(
                        json_build_object(
                            'session_date', s.session_date,
                            'status', a.status
                        ) ORDER BY s.session_date
                    ) FILTER (WHERE s.session_date IS NOT NULL),
                    '[]'
                ) as sessions
            FROM attendance a
            JOIN sessions s ON a.session_id = s.id
            JOIN enrollments e ON a.enrollment_id = e.id
            JOIN groups g ON e.group_id = g.id
            JOIN courses c ON g.course_id = c.id
            WHERE a.student_id = :student_id
            GROUP BY e.id, g.id, g.name, c.name, e.level_number
            ORDER BY e.created_at DESC
        """)

        result = self._session.exec(stmt, params={"student_id": student_id})
        rows = result.mappings().all()

        dtos = []
        for row in rows:
            sessions_raw = row["sessions"]
            if isinstance(sessions_raw, str):
                sessions_list = json.loads(sessions_raw)
            else:
                sessions_list = sessions_raw or []

            sessions = [
                SessionAttendanceRecord(
                    session_date=s["session_date"],
                    status=s["status"]
                )
                for s in sessions_list
            ]

            dtos.append(StudentEnrollmentAttendanceDTO(
                enrollment_id=row["enrollment_id"],
                group_id=row["group_id"],
                group_name=row["group_name"],
                course_name=row["course_name"],
                level_number=row["level_number"],
                present_count=row["present_count"],
                absent_count=row["absent_count"],
                sessions=sessions
            ))

        return dtos

    def link_parent(
        self,
        student_id: int,
        parent_id: int,
        relationship: Optional[str] = None,
        is_primary: bool = False,
    ) -> "StudentParent":
        """Link a student to a parent."""
        link = StudentParent(
            student_id=student_id,
            parent_id=parent_id,
            relationship=relationship,
            is_primary=is_primary,
        )
        self._session.add(link)
        self._session.flush()
        return link

    def link_parent_if_absent(self, student_id: int, parent_id: int) -> None:
        """Idempotent link; no ON CONFLICT because prod's student_parents may lack the PK (#231)."""
        exists = self._session.exec(
            select(StudentParent.student_id).where(
                StudentParent.student_id == student_id,
                StudentParent.parent_id == parent_id,
            )
        ).first()
        if exists is None:
            self.link_parent(student_id=student_id, parent_id=parent_id)

    def unlink_parent(self, student_id: int, parent_id: int) -> None:
        """Remove the link if present (no-op otherwise)."""
        self._session.exec(
            delete(StudentParent).where(
                StudentParent.student_id == student_id,
                StudentParent.parent_id == parent_id,
            )
        )

    def get_student_parents(self, student_id: int) -> list["StudentParent"]:
        """Get all parent links for a student."""
        stmt = select(StudentParent).where(StudentParent.student_id == student_id)
        return list(self._session.exec(stmt).all())


    def get_by_status(self, status: StudentStatus) -> list[Student]:
        """Get all students with a specific status."""
        stmt = select(Student).where(Student.status == status)
        return list(self._session.exec(stmt).all())

    def get_waiting_list(self) -> list[Student]:
        """Get all students on the waiting list, ordered by priority."""
        stmt = (
            select(Student)
            .where(Student.status == StudentStatus.WAITING)
            .order_by(Student.waiting_priority.nulls_last())
        )
        return list(self._session.exec(stmt).all())

    def get_active_enrollment_with_details(
        self, student_id: int
    ) -> Optional[Tuple[int, str, int, str, int, Optional[str], int]]:
        """
        Get active enrollment with joined group, course, and instructor details.
        Returns: (enrollment_id, group_name, group_id, course_name, course_id, instructor_name, level_number) or None.
        """
        from app.modules.enrollments.models.enrollment_models import Enrollment
        from app.modules.academics.models.group_models import Group
        from app.modules.academics.models.course_models import Course
        from app.modules.auth.models.auth_models import User
        from app.modules.hr.models.employee_models import Employee

        stmt = (
            select(
                Enrollment.id,
                Group.name,
                Group.id,
                Course.name,
                Course.id,
                Employee.full_name.label("instructor_name"),
                Enrollment.level_number,
            )
            .join(Group, Enrollment.group_id == Group.id)
            .join(Course, Group.course_id == Course.id)
            .outerjoin(User, Group.instructor_id == User.id)
            .outerjoin(Employee, User.employee_id == Employee.id)
            .where(
                Enrollment.student_id == student_id,
                Enrollment.status == "active",
            )
            .order_by(Enrollment.created_at.desc())
            .limit(1)
        )
        result = self._session.exec(stmt).first()
        return result

    def get_student_with_parent(
        self, student_id: int
    ) -> Tuple[Optional[Student], Optional["Parent"]]:
        """Get a student with their primary parent (if any).
        
        Returns:
            Tuple of (student, parent) where parent may be None.
        """
        from app.modules.crm.models.parent_models import Parent
        
        # Get student
        student = self.get_by_id(student_id)
        if not student:
            return None, None
        
        # Get primary parent
        stmt = (
            select(Parent)
            .join(StudentParent, Parent.id == StudentParent.parent_id)
            .where(
                StudentParent.student_id == student_id,
                StudentParent.is_primary == True
            )
        )
        parent = self._session.exec(stmt).first()
        return student, parent