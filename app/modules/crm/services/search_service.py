"""
SearchService - Handles student search, listing, and counting operations.
Delegates to SearchRepository for raw SQL queries.
"""
from collections import defaultdict
from typing import List, Literal, Optional

from app.db.uow import UnitOfWork
from app.modules.crm.repositories import SearchRepository
from app.modules.crm.models.student_models import StudentStatus
from app.modules.crm.schemas import (
    AgeBucketDTO,
    StudentGroupBucketDTO,
    StudentSummaryDTO,
    StudentGroupedResultDTO,
    StudentFilterDTO,
    StudentFilterResultDTO,
)
from app.modules.crm.schemas.student_schemas import StudentStatusSummaryDTO
from app.modules.crm.schemas.waiting_list import WaitingListStudentDTO


def _default_age_bracket(age: int) -> str:
    """Age bracket key used when the caller gives no custom buckets."""
    if 4 <= age < 7:
        return "age_4_7"
    if 7 <= age < 9:
        return "age_7_9"
    if 9 <= age < 12:
        return "age_9_12"
    if 12 <= age < 15:
        return "age_12_15"
    if age >= 15:
        return "age_15_plus"
    return "unknown"


class SearchService:
    """Service for student search and listing operations."""

    def __init__(self, uow: UnitOfWork) -> None:
        self._search_repo = SearchRepository(uow.session)

    def search(self, query: str, skip: int = 0, limit: int = 50) -> List[StudentSummaryDTO]:
        """One page of students matching ``query`` by name or phone."""
        return self._search_repo.search(query, skip, limit)

    def count_search(self, query: str) -> int:
        """How many students match ``query`` by name or phone."""
        return self._search_repo.count_search(query)

    def list_all(self, skip: int = 0, limit: int = 200) -> List[StudentSummaryDTO]:
        """List all students with pagination."""
        return self._search_repo.list_all(skip, limit)

    def count(self, active_only: bool = True) -> int:
        """Count total students."""
        return self._search_repo.count(active_only)

    def get_by_status(self, status, skip: int = 0, limit: int | None = None) -> List:
        """Get students with a specific status."""
        return self._search_repo.get_by_status(status, skip, limit)

    def get_waiting_list(self) -> List[WaitingListStudentDTO]:
        """Get all students on the waiting list with unpaid balance and age."""
        return self._search_repo.get_waiting_list()

    def get_status_summary(self) -> StudentStatusSummaryDTO:
        """Get summary counts by status."""
        return self._search_repo.get_status_summary()

    def get_grouped(
        self,
        group_by: Literal["status", "gender", "age_bucket"],
        filters: StudentFilterDTO,
        include_inactive: bool = False,
        age_buckets: Optional[List[AgeBucketDTO]] = None,
        skip: int = 0,
        limit: int = 50,
    ) -> StudentGroupedResultDTO:
        """Group the students matching ``filters`` (same criteria as filter_students, #350).

        Without a status filter, inactive students are left out unless include_inactive.
        ``age_buckets`` replaces the default age brackets; skip/limit page within each group.
        """
        if not filters.status and not include_inactive:
            filters = filters.model_copy(update={
                "status": [s.value for s in StudentStatus if s != StudentStatus.INACTIVE],
            })
        students = [
            StudentSummaryDTO(
                id=s.id,
                full_name=s.full_name,
                phone=s.phone,
                gender=s.gender,
                status=s.status,
                current_group_id=s.current_group_id,
                current_group_name=s.current_group_name,
                date_of_birth=s.date_of_birth,
                has_unpaid_balance=s.has_unpaid_balance,
                age=s.age,
            )
            for s in self._search_repo.filter_students_unpaged(filters)
        ]

        buckets: dict[str, list[StudentSummaryDTO]] = defaultdict(list)
        for student in students:
            buckets[self._group_key(group_by, student, age_buckets)].append(student)

        if group_by == "age_bucket" and age_buckets:
            order = [b.key for b in age_buckets] + ["unknown"]
            labels = {b.key: b.label for b in age_buckets}
            keys = [k for k in order if k in buckets]
        else:
            labels = {}
            keys = sorted(buckets)

        groups = [
            StudentGroupBucketDTO(
                key=key,
                label=labels.get(key) or (key.capitalize() if group_by == "status" else key.replace("_", " ").title()),
                count=len(buckets[key]),
                students=buckets[key][skip:skip + limit],
            )
            for key in keys
        ]
        return StudentGroupedResultDTO(
            group_by=group_by,
            total_unique_students=len(students),
            groups=groups,
            total=sum(len(g.students) for g in groups),
        )

    @staticmethod
    def _group_key(group_by: str, student: StudentSummaryDTO, age_buckets: Optional[List[AgeBucketDTO]]) -> str:
        if group_by == "status":
            return student.status
        if group_by == "gender":
            return student.gender or "unknown"
        if student.age is None:
            return "unknown"
        if age_buckets:
            return next((b.key for b in age_buckets if b.contains(student.age)), "unknown")
        return _default_age_bracket(student.age)

    def filter_students(self, filters: StudentFilterDTO) -> StudentFilterResultDTO:
        """
        Filter students based on multiple criteria using optimized raw SQL with CTEs.
        """
        return self._search_repo.filter_students(filters)