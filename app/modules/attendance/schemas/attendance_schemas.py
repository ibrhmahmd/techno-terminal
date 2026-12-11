"""
app/modules/attendance/schemas/attendance_schemas.py
────────────────────────────────────────────────────
Typed input and output DTOs for the Attendance service layer.
"""
from typing import Literal
from pydantic import BaseModel, Field

AttendanceStatus = Literal["present", "absent", "cancelled"]

# Request-only: clears a saved mark (no row = not taken); never stored or returned (#342).
NOT_TAKEN = "not_taken"
MarkStatus = Literal["present", "absent", "cancelled", "not_taken"]


class StudentAttendanceItem(BaseModel):
    """Individual student attendance entry for marking."""
    student_id: int = Field(..., gt=0, description="Student ID must be positive")
    status: MarkStatus = Field(
        ..., description="present, absent or cancelled; not_taken clears the student's saved mark"
    )


class SessionAttendanceRowDTO(BaseModel):
    """Output DTO for a student's attendance in a single session."""
    student_id: int
    status: AttendanceStatus


class MarkAttendanceResponseDTO(BaseModel):
    """Output DTO detailing how many records were affected."""
    marked: int
    skipped: list[int]
