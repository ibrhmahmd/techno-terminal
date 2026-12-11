"""
StudentGroupBucketDTO - A single group bucket in grouped results.
"""
from typing import List, Optional
from pydantic import BaseModel, Field, model_validator

from .student_summary_dto import StudentSummaryDTO


class StudentGroupBucketDTO(BaseModel):
    """A bucket/group in grouped student results."""
    model_config = {"frozen": True}

    key: str  # e.g., "active", "male", "10-15"
    label: str  # Human readable label
    count: int
    students: List[StudentSummaryDTO]


class AgeBucketDTO(BaseModel):
    """A custom age range for grouping (#350); min and max are inclusive, either may be open."""
    model_config = {"frozen": True}

    key: str
    label: str
    min: Optional[int] = Field(None, ge=0)
    max: Optional[int] = Field(None, ge=0)

    @model_validator(mode="after")
    def _min_not_above_max(self) -> "AgeBucketDTO":
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError(f"Age bucket {self.key!r}: min is above max.")
        return self

    def contains(self, age: int) -> bool:
        return (self.min is None or age >= self.min) and (self.max is None or age <= self.max)
