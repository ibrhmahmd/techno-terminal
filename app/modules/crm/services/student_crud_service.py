"""
StudentCrudService - Handles student CRUD operations and status management.
Implements IStudentService protocol with automatic activity logging.
"""
from datetime import date, datetime
from typing import Optional, List

from app.shared.datetime_utils import date_at_utc_midnight
from app.modules.crm.models.student_models import Student, StudentStatus
from app.modules.crm.schemas.student_schemas import UpdateStudentDTO, RegisterStudentCommandDTO, RegisterStudentResultDTO, StudentSiblingDTO
from app.modules.crm.schemas import (
    LogRegistrationDTO,
    LogStatusChangeDTO,
    LogDeletionDTO,
    StudentSummaryDTO,
)
from app.db.uow import UnitOfWork
from app.modules.crm.repositories.student_repository import StudentRepository
from app.modules.crm.repositories.parent_repository import ParentRepository
from app.modules.crm.services.activity_service import StudentActivityService
from app.shared.audit_utils import apply_create_audit, apply_update_audit
from app.shared.exceptions import NotFoundError, ConflictError


class StudentCrudService:
    """Service for student CRUD operations and status management with activity logging."""
    
    def __init__(
        self,
        uow: UnitOfWork,
        activity_svc: Optional[StudentActivityService] = None,
    ) -> None:
        self._uow = uow
        self._students = StudentRepository(uow.session)
        self._parents = ParentRepository(uow.session)
        self._activity_svc = activity_svc
    
    def register_student(
        self,
        command_dto: RegisterStudentCommandDTO,
    ) -> RegisterStudentResultDTO:
        """
        Registers a student and links them to an existing parent as primary contact.
        Returns (student, siblings) so the UI can offer the sibling discount.
        """
        # Validate parent exists if provided
        if command_dto.parent_id is not None:
            parent = self._parents.get_by_id(command_dto.parent_id)
            if not parent:
                raise NotFoundError(f"Parent with ID {command_dto.parent_id} not found.")
        
        # Prepare date of birth
        dob = command_dto.student_data.date_of_birth
        if dob is not None and isinstance(dob, date) and not isinstance(dob, datetime):
            dob = date_at_utc_midnight(dob)

        # Check for duplicate student (exact case-insensitive full_name + date_of_birth)
        if dob is not None:
            existing_student = self._students.get_by_name_and_dob(
                command_dto.student_data.full_name, dob
            )
            if existing_student:
                raise ConflictError(
                    f"Student with name '{command_dto.student_data.full_name}' and date of birth '{dob.date()}' already exists."
                )
        
        # Resolve initial status (default to waiting if not specified)
        status = command_dto.student_data.status
        if status is None:
            status = StudentStatus.WAITING

        # Create student
        student = Student(
            full_name=command_dto.student_data.full_name,
            date_of_birth=dob,
            gender=command_dto.student_data.gender,
            phone=command_dto.student_data.phone,
            notes=command_dto.student_data.notes,
            status=status,
        )
        apply_create_audit(student, user_id=command_dto.created_by_user_id)
        
        # Save student
        created_student = self._students.create(student)
        self._uow.flush()
        
        # Link parent if provided
        if command_dto.parent_id is not None:
            self._students.link_parent(
                student_id=created_student.id,
                parent_id=command_dto.parent_id,
                relationship=command_dto.relationship,
                is_primary=True,
            )

        # Log registration activity (before commit, part of the same transaction)
        if self._activity_svc:
            self._activity_svc.log_registration(
                LogRegistrationDTO(
                    student_id=created_student.id,
                    student_name=created_student.full_name,
                    performed_by=command_dto.created_by_user_id,
                )
            )

        self._uow.commit()

        # Get siblings for discount calculation
        siblings = self.find_siblings(created_student.id)
        return RegisterStudentResultDTO(student=created_student, siblings=siblings)
    
    def get_by_id(self, student_id: int) -> Optional[Student]:
        """Get a student by ID."""
        return self._students.get_by_id(student_id)
    
    def update_student(self, student_id: int, data: UpdateStudentDTO) -> Student:
        """Updates an existing student's fields."""
        student = self._students.get_by_id(student_id)
        if not student:
            raise NotFoundError(f"Student with ID {student_id} not found.")
        
        for key, value in data.model_dump(exclude_unset=True).items():
            if hasattr(student, key) and key != "id":
                setattr(student, key, value)
        
        apply_update_audit(student)
        self._uow.commit()
        self._uow.flush()
        return student
    
    def update_status(
        self,
        student_id: int,
        new_status: StudentStatus,
        notes: Optional[str] = None,
        changed_by_user_id: Optional[int] = None,
    ) -> Student:
        """Update student status with audit logging."""
        student = self._students.get_by_id(student_id)
        if not student:
            raise NotFoundError(f"Student with ID {student_id} not found.")
        
        old_status = student.status
        
        # Only proceed if status actually changed
        if old_status == new_status:
            return student
        
        student.status = new_status

        apply_update_audit(student)

        # Log status change activity
        if self._activity_svc:
            self._activity_svc.log_status_change(
                LogStatusChangeDTO(
                    student_id=student.id,
                    old_status=old_status.value if hasattr(old_status, 'value') else str(old_status),
                    new_status=new_status.value if hasattr(new_status, 'value') else str(new_status),
                    performed_by=changed_by_user_id,
                )
            )
        self._uow.commit()

        return student

    def toggle_status(self, student_id: int, performed_by: Optional[int] = None) -> Student:
        """Toggle student between active and inactive."""
        student = self._students.get_by_id(student_id)
        if not student:
            raise NotFoundError(f"Student with ID {student_id} not found.")

        old_status = student.status

        # Toggle between active and inactive (skipping waiting)
        if student.status == StudentStatus.ACTIVE:
            student.status = StudentStatus.INACTIVE
        elif student.status == StudentStatus.INACTIVE:
            student.status = StudentStatus.ACTIVE
        # If waiting, transition to active
        elif student.status == StudentStatus.WAITING:
            student.status = StudentStatus.ACTIVE

        apply_update_audit(student)

        # Log before the commit so the activity row is saved with the change (#59 sweep).
        if self._activity_svc:
            self._activity_svc.log_status_change(
                LogStatusChangeDTO(
                    student_id=student.id,
                    old_status=old_status.value if hasattr(old_status, 'value') else str(old_status),
                    new_status=student.status.value if hasattr(student.status, 'value') else str(student.status),
                    performed_by=performed_by,
                )
            )
        self._uow.commit()

        return student
    
    def set_waiting_priority(
        self,
        student_id: int,
        priority: int,
        notes: Optional[str] = None,
    ) -> Student:
        """Set waiting list priority for a student."""
        student = self._students.get_by_id(student_id)
        if not student:
            raise NotFoundError(f"Student with ID {student_id} not found.")
        
        old_priority = student.waiting_priority
        student.waiting_priority = priority
        
        if notes:
            student.waiting_notes = notes
        
        apply_update_audit(student)
        
        # Log priority change
        if self._activity_svc:
            self._activity_svc.log_activity(
                student_id=student_id,
                activity_type="status_change",
                activity_subtype="priority_change",
                reference_type="student",
                reference_id=student_id,
                description=f"Waiting priority changed from {old_priority} to {priority}",
                metadata={
                    "old_priority": old_priority,
                    "new_priority": priority,
                    "notes": notes,
                },
                performed_by=None,
            )
        
        self._uow.commit()
        return student
    
    def find_siblings(self, student_id: int) -> List[StudentSiblingDTO]:
        """Find siblings for a student (share same parent)."""
        # Get student's parents
        parent_links = list(self._students.get_student_parents(student_id))
        if not parent_links:
            return []
        
        # Get all sibling IDs (other children of these parents)
        sibling_ids = set()
        for link in parent_links:
            parent_id = link.parent_id
            children = self._parents.get_parent_students(parent_id)
            for child_link in children:
                if child_link.student_id != student_id:
                    sibling_ids.add(child_link.student_id)
        
        # Get sibling details
        siblings = []
        for sid in sibling_ids:
            sib = self._students.get_by_id(sid)
            if sib:
                siblings.append(StudentSiblingDTO(
                    id=sib.id,
                    full_name=sib.full_name,
                    date_of_birth=sib.date_of_birth,
                    gender=sib.gender,
                    status=str(sib.status) if sib.status else None,
                ))
        return siblings
    
    def _require_student_and_parent(self, student_id: int, parent_id: int) -> None:
        if not self._students.get_by_id(student_id):
            raise NotFoundError(f"Student with ID {student_id} not found.")
        if not self._parents.get_by_id(parent_id):
            raise NotFoundError(f"Parent with ID {parent_id} not found.")

    def link_parent(self, student_id: int, parent_id: int) -> None:
        """Link an existing parent to a student; linking twice is a no-op."""
        self._require_student_and_parent(student_id, parent_id)
        self._students.link_parent_if_absent(student_id, parent_id)
        self._uow.commit()

    def unlink_parent(self, student_id: int, parent_id: int) -> None:
        """Remove a parent link; unlinking a pair that is not linked is a no-op."""
        self._require_student_and_parent(student_id, parent_id)
        self._students.unlink_parent(student_id, parent_id)
        self._uow.commit()

    def get_student_parents(self, student_id: int) -> List["StudentParent"]:
        """Get all parent links for a student."""
        return list(self._students.get_student_parents(student_id))

    # ── Soft Delete Methods ─────────────────────────────────────────────────────

    def soft_delete_student(self, student_id: int, deleted_by: int) -> bool:
        """
        Soft delete a student (marks as deleted without removing from database).
        Payments stay live (#175). Does not commit: it is one step of the enrollments
        use case StudentDeletionService (ADR-0006), which commits once.
        """
        student = self._students.get_by_id(student_id)
        if not student:
            return False

        # Check if already deleted
        if getattr(student, 'deleted_at', None) is not None:
            return False

        # Perform soft delete
        success = self._students.soft_delete_student(student_id, deleted_by)
        if success:
            # Log before the commit so the activity row is saved too (#59).
            if self._activity_svc:
                self._activity_svc.log_deletion(
                    LogDeletionDTO(
                        student_id=student_id,
                        student_name=student.full_name,
                        performed_by=deleted_by,
                    )
                )

        return success

    def restore_student(self, student_id: int, restored_by: Optional[int] = None) -> bool:
        """Restore a previously soft-deleted student (and payments voided by the legacy delete cascade)."""
        student = self._students.get_by_id(student_id, include_deleted=True)
        if not student:
            return False

        # Check if actually deleted
        if getattr(student, 'deleted_at', None) is None:
            return False

        success = self._students.restore_student(student_id)
        if success:
            # Log before the commit so the activity row is saved too (#59 sweep).
            if self._activity_svc:
                self._activity_svc.log_registration(
                    LogRegistrationDTO(
                        student_id=student_id,
                        student_name=student.full_name,
                        performed_by=restored_by,
                    )
                )
            self._uow.commit()

        return success

    def hard_delete_student(self, student_id: int) -> bool:
        """
        Permanently delete a student and all related data.
        Admin-only operation - cannot be undone.
        """
        student = self._students.get_by_id(student_id, include_deleted=True)
        if not student:
            return False

        success = self._students.hard_delete(student_id)
        if success:
            self._uow.commit()
        return success

    def list_deleted_students(self, limit: int = 100, offset: int = 0) -> List[StudentSummaryDTO]:
        """List all soft-deleted students (for admin recovery)."""
        return self._students.get_deleted(limit=limit, offset=offset)
