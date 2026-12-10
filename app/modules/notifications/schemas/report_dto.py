from decimal import Decimal
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict


class PaymentDetailItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    student_name: str
    group_name: str
    amount: float
    payment_type: str


class SessionDetailItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    instructor_name: str
    session_time: str
    present_count: int
    absent_count: int
    cancelled_count: int
    student_names_present: str
    student_names_absent: str


class PaymentTypeGroup(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    payment_type: str
    subtotal: float
    count: int
    items: list[PaymentDetailItem]


class InstructorSummaryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    instructor_name: str
    session_count: int


class UnpaidAttendeeItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    student_name: str
    group_name: str
    amount_owed: float
    payment_status: str


class TopDebtorItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    student_name: str
    amount_owed: float


class OutstandingByGroupItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    group_name: str
    course_name: str
    debtor_count: int
    total_outstanding: float


class TomorrowPreviewDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    session_count: int = 0
    expected_student_count: int = 0
    unpaid_attendees: list[UnpaidAttendeeItem] = []
    has_sessions: bool = False


class DailyReportAggregateDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    date: str
    total_revenue: float
    new_enrollments: int
    sessions_held: int
    absent_count: int
    present_count: int
    attendance_rate: float
    payment_count: int
    payment_methods: dict[str, int]
    payment_details: list[PaymentDetailItem]
    instructors_list: list[str]
    session_details: list[SessionDetailItem] = []
    payments_by_type: list[PaymentTypeGroup] = []
    instructor_summary: list[InstructorSummaryItem] = []
    
    # Cumulative Debtors (3+ sessions attended)
    cumulative_unpaid_debtors: list[UnpaidAttendeeItem] = []
    total_outstanding_debt: float = 0.0
    debtor_count: int = 0
    top_debtors: list[TopDebtorItem] = []
    outstanding_by_group: list[OutstandingByGroupItem] = []
    today_unpaid_attendees: list[UnpaidAttendeeItem] = []
    tomorrow_preview: TomorrowPreviewDTO = TomorrowPreviewDTO()
    # Sections whose query failed; the email shows "Data unavailable" rather than an empty list.
    unavailable_sections: list[str] = []


class ReportDeliveryResult(BaseModel):
    report_type: str
    period_start: date
    outcome: Literal[
        "delivered",
        "partial",
        "failed",
        "nothing_to_send",
        "disabled",
        "not_configured",
    ]
    sent: int = 0
    failed: int = 0
    skipped: int = 0
    errors: list[str] = []


class PeriodReportAggregateDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    total_revenue: Decimal = Decimal("0.00")
    new_students: int = 0
    attendance_rate: float = 0.0
    new_enrollments: int = 0
    active_students: int = 0
    total_sessions: int = 0
    debtor_count: int = 0
    total_debt: float = 0.0
    dropped_enrollments: int = 0
    top_groups: str = ""
    revenue_by_course: str = ""
    top_courses: str = ""
    revenue_breakdown: str = ""
    top_instructors: str = ""
    course_performance_matrix: str = ""
    session_details: list[SessionDetailItem] = []
    payment_details: list[PaymentDetailItem] = []
    payments_by_type: list[PaymentTypeGroup] = []
    cumulative_unpaid_debtors: list[UnpaidAttendeeItem] = []
    top_debtors: list[TopDebtorItem] = []
