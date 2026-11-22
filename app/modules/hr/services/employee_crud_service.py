"""Employee CRUD Service

Business logic for employee operations with strict DTO contracts.
"""
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.db.uow import UnitOfWork
from app.modules.auth import set_login_active, sync_supabase_ban
from app.modules.hr.repositories import EmployeeRepository, StaffAccountRepository
from app.modules.hr.schemas import (
    CreateEmployeeDTO,
    EmployeeReadDTO,
    EmployeeListResponseDTO,
    UpdateEmployeeDTO,
)
from app.modules.hr.services.integrity_error_mapper import (
    translate_employee_integrity_error,
)
from app.shared.exceptions import BusinessRuleError, ConflictError, NotFoundError


class EmployeeCrudService:
    """Service for employee CRUD operations."""

    def __init__(self, uow: UnitOfWork):
        self._uow = uow
        self._employees = EmployeeRepository(uow.session)
        self._staff_accounts = StaffAccountRepository(uow.session)

    def _block_logins(self, employee) -> list[str | None]:
        """Deactivate every login linked to the employee, whichever side holds the link (#184).

        Returns their Supabase uids; the caller bans them after commit (#274).
        """
        return [
            set_login_active(self._uow, user.id, False)
            for user in self._staff_accounts.linked_users(employee)
        ]

    def _to_dto(self, employee) -> EmployeeReadDTO:
        """EmployeeReadDTO with ``has_account`` filled (#177)."""
        return EmployeeReadDTO.model_validate(employee).model_copy(
            update={"has_account": self._staff_accounts.has_account(employee)}
        )

    def create(self, dto: CreateEmployeeDTO) -> EmployeeReadDTO:
        """Create new employee.

        Args:
            dto: CreateEmployeeDTO with employee data

        Returns:
            EmployeeReadDTO of created employee

        Raises:
            ConflictError: If national ID or phone already exists
        """
        self._validate_unique_fields(dto)
        dto = self._normalize_employment_data(dto)

        try:
            employee = self._employees.create(dto)
            self._uow.flush()
            self._uow.commit()
        except IntegrityError as exc:
            self._uow.rollback()
            raise translate_employee_integrity_error(exc) from exc

        return self._to_dto(employee)

    def update(self, employee_id: int, dto: UpdateEmployeeDTO) -> EmployeeReadDTO:
        """Update existing employee.

        Args:
            employee_id: ID of employee to update
            dto: UpdateEmployeeDTO with partial data

        Returns:
            EmployeeReadDTO of updated employee

        Raises:
            NotFoundError: If employee not found
            ConflictError: If unique fields conflict
        """
        existing = self._employees.get_by_id(employee_id)
        if not existing:
            raise NotFoundError(f"Employee {employee_id} not found")

        self._validate_unique_fields(dto, exclude_id=employee_id)
        self._normalize_update_employment(dto, existing)

        blocked: list[str | None] = []
        try:
            updated = self._employees.update(employee_id, dto)
            # FR-011: deactivating an employee blocks their linked logins.
            if (
                getattr(dto, "model_fields_set", set())
                & {"is_active"}
                and dto.is_active is False
            ):
                blocked = self._block_logins(existing)
            self._uow.flush()
            self._uow.commit()
        except IntegrityError as exc:
            self._uow.rollback()
            raise translate_employee_integrity_error(exc) from exc

        sync_supabase_ban(blocked, banned=True)
        return self._to_dto(updated)

    def get_by_id(self, employee_id: int) -> EmployeeReadDTO:
        """Get employee by ID.

        Args:
            employee_id: Employee ID

        Returns:
            EmployeeReadDTO

        Raises:
            NotFoundError: If employee not found
        """
        emp = self._employees.get_by_id(employee_id)
        if not emp:
            raise NotFoundError(f"Employee {employee_id} not found")
        return self._to_dto(emp)

    def delete_employee(self, employee_id: int, actor_user_id: int) -> None:
        """Soft-delete an employee and block any linked login.

        The record is kept for historical references (instructor assignments,
        task logs); identity fields become reusable for re-hire.

        Args:
            employee_id: ID of the employee to delete
            actor_user_id: Local user ID of the acting admin (audit trail)

        Raises:
            NotFoundError: If the employee is missing or already deleted
            BusinessRuleError: If the employee instructs any active group
        """
        existing = self._employees.get_by_id(employee_id)
        if not existing:
            raise NotFoundError(f"Employee {employee_id} not found")

        # #287: a deleted instructor must not be left on live groups.
        active_groups = self._employees.count_active_groups_taught(employee_id)
        if active_groups:
            raise BusinessRuleError(
                f"Cannot delete employee {employee_id}: instructor of {active_groups} "
                "active group(s). Reassign them first."
            )

        blocked = self._block_logins(existing)

        self._employees.soft_delete(employee_id, actor_user_id)
        self._uow.flush()
        self._uow.commit()
        sync_supabase_ban(blocked, banned=True)

    def restore_employee(self, employee_id: int) -> EmployeeReadDTO:
        """Restore a soft-deleted employee.

        Restoration is refused when any identity field of the deleted record
        now collides with a LIVE employee (e.g. after a re-hire). Every
        colliding field is reported together. A restored employee's linked
        login stays blocked; re-enabling it is a separate admin decision.

        Args:
            employee_id: ID of the deleted employee

        Returns:
            EmployeeReadDTO of the restored employee

        Raises:
            NotFoundError: If no employee exists with this ID
            ConflictError: If the employee is live or identities collide
        """
        emp = self._employees.get_by_id(employee_id, include_deleted=True)
        if not emp:
            raise NotFoundError(f"Employee {employee_id} not found")
        if emp.deleted_at is None:
            raise ConflictError(f"Employee {employee_id} is not deleted")

        snapshot = CreateEmployeeDTO(
            **{
                field: getattr(emp, field)
                for field in (
                    "full_name",
                    "phone",
                    "email",
                    "national_id",
                    "university",
                    "major",
                    "is_graduate",
                    "job_title",
                    "employment_type",
                    "monthly_salary",
                    "contract_percentage",
                    "is_active",
                )
            }
        )
        self._validate_unique_fields(snapshot, exclude_id=employee_id)

        try:
            self._employees.restore(employee_id)
            self._uow.flush()
            self._uow.commit()
        except IntegrityError as exc:
            self._uow.rollback()
            raise translate_employee_integrity_error(exc) from exc

        refreshed = self._employees.get_by_id(employee_id)
        assert refreshed is not None
        return self._to_dto(refreshed)

    def list_paginated(
        self,
        page: int = 1,
        page_size: int = 20,
        include_deleted: bool = False,
    ) -> EmployeeListResponseDTO:
        """List employees with pagination.

        Args:
            page: Page number (1-indexed)
            page_size: Items per page
            include_deleted: Include soft-deleted employees (admin discovery)

        Returns:
            EmployeeListResponseDTO with paginated results
        """
        result = self._employees.list_all(page, page_size, include_deleted)
        return EmployeeListResponseDTO(
            items=[EmployeeReadDTO.model_validate(e) for e in result.items],
            total=result.total,
            page=page,
            page_size=page_size,
        )

    def list_active(self) -> list[EmployeeReadDTO]:
        """List all active employees.

        Returns:
            List of EmployeeReadDTO
        """
        employees = self._employees.list_active()
        return [EmployeeReadDTO.model_validate(e) for e in employees]

    def _validate_unique_fields(
        self, dto: CreateEmployeeDTO, exclude_id: Optional[int] = None
    ) -> None:
        """Validate national ID, phone, and email uniqueness.

        Every colliding field is reported together in a single error so the
        admin sees all problems at once instead of one per attempt.

        Args:
            dto: DTO with fields to check
            exclude_id: Optional ID to exclude (for updates)

        Raises:
            ConflictError: If any field collides with an existing employee
        """
        conflicts: list[str] = []

        if dto.national_id:
            existing = self._employees.find_by_national_id(
                dto.national_id, exclude_id
            )
            if existing:
                conflicts.append("national_id: already in use")

        if dto.phone:
            existing = self._employees.find_by_phone(dto.phone, exclude_id)
            if existing:
                conflicts.append("phone: already in use")

        if dto.email:
            existing = self._employees.find_by_email(dto.email, exclude_id)
            if existing:
                conflicts.append("email: already in use")

        if conflicts:
            raise ConflictError("; ".join(conflicts))

    def _normalize_employment_data(
        self, dto: CreateEmployeeDTO
    ) -> CreateEmployeeDTO:
        """Normalize employment type and contract percentage on create.

        Args:
            dto: DTO to normalize

        Returns:
            Normalized DTO
        """
        if dto.employment_type != "contract":
            dto.contract_percentage = None
        elif dto.contract_percentage is None:
            dto.contract_percentage = 25.0
        return dto

    def _normalize_update_employment(
        self,
        dto: UpdateEmployeeDTO,
        existing,
    ) -> None:
        """Normalize employment data on partial update in place.

        Runs whenever employment fields are touched so the DB CHECK constraint
        (`employees_contract_pct_check`) can never be violated:

        - Effective type is the incoming value when provided, else the stored one.
        - Non-contract employees never keep a contract percentage (explicit clear).
        - Switching to contract without a percentage applies the 25% default.

        Args:
            dto: Partial update DTO; mutated in place
            existing: Current Employee entity
        """
        employment_touched = (
            dto.model_fields_set & {"employment_type", "contract_percentage"}
        )
        if not employment_touched:
            return

        effective_type = (
            dto.employment_type
            if dto.employment_type is not None
            else existing.employment_type
        )

        if effective_type != "contract":
            dto.contract_percentage = None
        elif dto.contract_percentage is None:
            dto.contract_percentage = 25.0
