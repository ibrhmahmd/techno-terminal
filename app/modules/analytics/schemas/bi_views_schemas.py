"""
app/modules/analytics/schemas/bi_views_schemas.py
───────────────────────────────────────────────
One read DTO per v_bi_* view (ADR-0012). numeric maps to float; every field not
a key of an inner-joined row is Optional (Postgres reports all view columns nullable).
"""

from datetime import date
from typing import Optional
from pydantic import BaseModel, ConfigDict


class BiAttendanceRateDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: Optional[str] = None
    records: Optional[int] = None
    pct: Optional[float] = None


class BiAvgRevenuePerStudentDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    paying_students: Optional[int] = None
    total_revenue: Optional[float] = None
    avg_revenue_per_student: Optional[float] = None


class BiBilledVsCollectedDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    total_billed_gross: Optional[float] = None
    total_discounts: Optional[float] = None
    total_billed_net: Optional[float] = None
    enrollment_count: Optional[int] = None
    unique_students: Optional[int] = None
    total_collected: Optional[float] = None
    collection_rate_pct: Optional[float] = None


class BiContractInstructorCostDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    employee_id: int
    full_name: Optional[str] = None
    revenue_share_pct: Optional[float] = None
    active_groups: Optional[int] = None
    active_enrollments: Optional[int] = None
    total_level_value: Optional[float] = None
    estimated_cost: Optional[float] = None


class BiContractInstructorsIdleDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    employee_id: int
    full_name: Optional[str] = None
    employment_type: Optional[str] = None


class BiCoursePerformanceDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    course_id: int
    course: Optional[str] = None
    category: Optional[str] = None
    price_per_level: Optional[float] = None
    groups: Optional[int] = None
    students: Optional[int] = None
    revenue: Optional[float] = None
    total_billed: Optional[float] = None
    collection_rate_pct: Optional[float] = None


class BiCurrentWaitDurationDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    avg_days_waiting: Optional[float] = None
    longest_wait_days: Optional[int] = None
    shortest_wait_days: Optional[int] = None
    median_wait_days: Optional[float] = None
    waiting_students: Optional[int] = None


class BiDemographicsCompletenessDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    missing_demographics: Optional[int] = None
    missing_gender: Optional[int] = None
    missing_dob: Optional[int] = None
    total_students: Optional[int] = None
    completeness_pct: Optional[float] = None


class BiEnrollmentStatusDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: Optional[str] = None
    enrollments: Optional[int] = None
    pct: Optional[float] = None


class BiFoundingCohortStatusDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: Optional[str] = None
    student_count: Optional[int] = None


class BiGenderAgeBreakdownDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    gender: Optional[str] = None
    student_count: Optional[int] = None
    avg_age: Optional[float] = None
    min_age: Optional[int] = None
    max_age: Optional[int] = None


class BiGroupsOverCapacityDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    group_id: int
    group_name: Optional[str] = None
    course_name: Optional[str] = None
    max_capacity: Optional[int] = None
    enrolled: Optional[int] = None
    over_by: Optional[int] = None


class BiHeadcountByTypeDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    employment_type: Optional[str] = None
    headcount: Optional[int] = None
    total_monthly_salary: Optional[float] = None


class BiInstructorLoadDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    employee_id: int
    full_name: Optional[str] = None
    employment_type: Optional[str] = None
    active_groups: Optional[int] = None
    active_students: Optional[int] = None


class BiKpiHeaderDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    active_students: Optional[int] = None
    waiting_students: Optional[int] = None
    new_students_this_month: Optional[int] = None
    revenue_this_month: Optional[float] = None
    revenue_all_time: Optional[float] = None
    collection_rate_pct: Optional[float] = None
    avg_revenue_per_student: Optional[float] = None
    active_groups: Optional[int] = None
    total_courses: Optional[int] = None
    groups_over_capacity: Optional[int] = None
    idle_contract_instructors: Optional[int] = None
    demographics_completeness_pct: Optional[float] = None


class BiMonthlyRevenueDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    month: Optional[str] = None
    month_date: Optional[date] = None
    num_payments: Optional[int] = None
    revenue: Optional[float] = None


class BiNewStudentsMonthlyDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    month: Optional[str] = None
    month_date: Optional[date] = None
    new_students: Optional[int] = None


class BiPaymentCompletenessDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    payment_state: Optional[str] = None
    enrollments: Optional[int] = None
    billed: Optional[float] = None
    collected: Optional[float] = None
    pct_of_enrollments: Optional[float] = None


class BiPaymentMethodMixDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    payment_method: Optional[str] = None
    receipt_count: Optional[int] = None
    total_collected: Optional[float] = None
    pct_of_total: Optional[float] = None


class BiWaitingConversionStatsDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    total_conversions: Optional[int] = None
    avg_days_to_convert: Optional[float] = None
    min_days: Optional[int] = None
    max_days: Optional[int] = None
    median_days: Optional[float] = None


class BiWaitingListByMonthDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    joined_month: Optional[str] = None
    joined_month_date: Optional[date] = None
    waiting_students: Optional[int] = None


class BiWaitingListSummaryDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    waiting_total: Optional[int] = None
    waiting_with_enrollment: Optional[int] = None
    waiting_never_enrolled: Optional[int] = None


class BiWeeklyScheduleDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    day: Optional[str] = None
    afternoon_groups: Optional[int] = None
    evening_groups: Optional[int] = None
    total_groups: Optional[int] = None
    students_enrolled: Optional[int] = None
