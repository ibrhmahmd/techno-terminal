"""
app/modules/analytics/schemas/finance_views_schemas.py
──────────────────────────────────────────────────────
One read DTO per v_finance_* view (ADR-0012). numeric maps to float.
"""

from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict


class FinanceSummaryDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    revenue_this_month: Optional[float] = None
    total_net_revenue: Optional[float] = None
    ar_enrollment_count: Optional[int] = None
    ar_total_owed: Optional[float] = None
    high_risk_count: Optional[int] = None
    high_risk_total_owed: Optional[float] = None
    discounts_this_month: Optional[float] = None
    active_contract_payroll: Optional[float] = None
    waiting_list_potential: Optional[float] = None


class FinanceOutstandingBalancesDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    student_id: int
    student_name: Optional[str] = None
    phone: Optional[str] = None
    enrollment_id: int
    group_name: Optional[str] = None
    course_name: Optional[str] = None
    level_number: Optional[int] = None
    enrollment_status: Optional[str] = None
    amount_due: Optional[float] = None
    discount_applied: Optional[float] = None
    net_due: Optional[float] = None
    total_paid: Optional[float] = None
    balance_owed: Optional[float] = None
    enrolled_at: Optional[date] = None
    days_since_enrollment: Optional[int] = None


class FinanceMonthlyRevenueDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    month: Optional[date] = None
    receipt_count: Optional[int] = None
    payment_line_count: Optional[int] = None
    gross_collected: Optional[float] = None
    total_refunded: Optional[float] = None
    total_charged: Optional[float] = None
    net_revenue: Optional[float] = None


class FinanceRevenueByCourseDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    course_id: int
    course_name: Optional[str] = None
    enrollment_count: Optional[int] = None
    total_billed: Optional[float] = None
    total_discounts: Optional[float] = None
    net_billed: Optional[float] = None
    net_collected: Optional[float] = None
    outstanding: Optional[float] = None
    collection_rate_pct: Optional[float] = None


class FinanceCollectionRateByGroupDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    group_id: int
    group_name: Optional[str] = None
    course_name: Optional[str] = None
    group_status: Optional[str] = None
    active_enrollments: Optional[int] = None
    total_net_due: Optional[float] = None
    total_collected: Optional[float] = None
    total_outstanding: Optional[float] = None
    collection_rate_pct: Optional[float] = None


class FinancePaymentMethodBreakdownDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    month: Optional[date] = None
    payment_method: Optional[str] = None
    receipt_count: Optional[int] = None
    amount_collected: Optional[float] = None


class FinanceContractInstructorCostsDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    group_level_id: int
    course_name: Optional[str] = None
    group_name: Optional[str] = None
    level_number: Optional[int] = None
    level_status: Optional[str] = None
    effective_from: Optional[datetime] = None
    effective_to: Optional[datetime] = None
    instructor_name: Optional[str] = None
    contract_percentage: Optional[float] = None
    revenue_collected: Optional[float] = None
    instructor_cost: Optional[float] = None
    net_after_instructor: Optional[float] = None


class FinancePartTimeGroupAllocationDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    employee_id: int
    instructor_name: Optional[str] = None
    monthly_salary: Optional[float] = None
    group_id: int
    group_name: Optional[str] = None
    course_name: Optional[str] = None
    level_number: Optional[int] = None
    level_status: Optional[str] = None
    sessions_planned: Optional[int] = None
    effective_from: Optional[datetime] = None
    effective_to: Optional[datetime] = None
    enrolled_students: Optional[int] = None
    round_revenue: Optional[float] = None


class FinanceTotalPayrollVsRevenueDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    month: Optional[date] = None
    net_revenue: Optional[float] = None
    contract_instructor_cost: Optional[float] = None
    fixed_staff_cost: Optional[float] = None
    total_known_cost: Optional[float] = None
    estimated_profit: Optional[float] = None


class FinanceDiscountImpactDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    month: Optional[date] = None
    course_name: Optional[str] = None
    total_enrollments: Optional[int] = None
    discounted_enrollments: Optional[int] = None
    gross_billed: Optional[float] = None
    total_discount_given: Optional[float] = None
    discount_rate_pct: Optional[float] = None
    net_after_discount: Optional[float] = None


class FinanceHighRiskBalancesDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    student_id: int
    student_name: Optional[str] = None
    phone: Optional[str] = None
    enrollment_id: int
    group_name: Optional[str] = None
    course_name: Optional[str] = None
    level_number: Optional[int] = None
    enrolled_at: Optional[date] = None
    days_overdue: Optional[int] = None
    amount_due: Optional[float] = None
    discount_applied: Optional[float] = None
    net_due: Optional[float] = None
    total_paid: Optional[float] = None
    balance_owed: Optional[float] = None
    aging_bucket: Optional[str] = None


class FinanceGroupRevenueSummaryDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    group_id: int
    group_name: Optional[str] = None
    course_name: Optional[str] = None
    group_status: Optional[str] = None
    total_enrollments: Optional[int] = None
    active_enrollments: Optional[int] = None
    dropped_enrollments: Optional[int] = None
    transferred_enrollments: Optional[int] = None
    gross_billed: Optional[float] = None
    discounts_given: Optional[float] = None
    net_billed: Optional[float] = None
    net_collected: Optional[float] = None
    outstanding: Optional[float] = None


class FinanceWaitingListRevenuePotentialDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    course_id: int
    course_name: Optional[str] = None
    waiting_students: Optional[int] = None
    avg_enrollment_fee: Optional[float] = None
    potential_revenue_egp: Optional[float] = None
