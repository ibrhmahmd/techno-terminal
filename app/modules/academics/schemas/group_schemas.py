"""
app/modules/academics/schemas/group_schemas.py
───────────────────────────────────────────────
Input DTOs for the Group entity.
"""
from datetime import date, time
from typing import Literal, Optional
from pydantic import BaseModel, model_validator
from app.modules.academics.constants import GroupStatus
from app.shared.time_helpers import validate_times

WeekDay = Literal[
    "Monday", "Tuesday", "Wednesday", "Thursday",
    "Friday", "Saturday", "Sunday"
]


class ScheduleInput(BaseModel):
    """Nested schedule object for group creation/updates."""
    day: WeekDay
    time_start: time
    time_end: time

    @model_validator(mode="after")
    def validate_time_window(self) -> "ScheduleInput":
        validate_times(self.time_start, self.time_end)
        return self


class ScheduleGroupInput(BaseModel):
    """Input for GroupService.schedule_group()."""
    course_id: int
    instructor_id: int
    schedule: ScheduleInput
    notes: Optional[str] = None
    max_capacity: int = 15
    name: Optional[str] = None  # blank or missing: "{course} - {day} {time}"
    start_date: Optional[date] = None  # first session; missing: next matching weekday

    @model_validator(mode="after")
    def validate_name_and_start_date(self) -> "ScheduleGroupInput":
        self.name = (self.name or "").strip() or None
        if self.start_date and self.start_date.strftime("%A") != self.schedule.day:
            raise ValueError(
                f"start_date {self.start_date} is a {self.start_date.strftime('%A')}, "
                f"but the group meets on {self.schedule.day}."
            )
        return self


class UpdateGroupDTO(BaseModel):
    """Partial update DTO for GroupService.update_group()."""
    name: Optional[str] = None
    course_id: Optional[int] = None
    level_number: Optional[int] = None
    max_capacity: Optional[int] = None
    instructor_id: Optional[int] = None
    default_day: Optional[str] = None
    default_time_start: Optional[time] = None
    default_time_end: Optional[time] = None
    notes: Optional[str] = None
    status: Optional[GroupStatus] = None


class EnrichedGroupDTO(BaseModel):
    """
    Data Transfer Object for an Enriched Group.
    Includes course and instructor names directly.
    """
    id: int
    group_name: str
    course_id: int
    course_name: str
    instructor_id: Optional[int] = None
    instructor_name: str
    level_number: int
    default_day: Optional[str] = None
    default_time_start: Optional[time] = None
    default_time_end: Optional[time] = None
    max_capacity: Optional[int] = None
    notes: Optional[str] = None
    status: str
    current_student_count: int
