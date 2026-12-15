"""
app/modules/analytics/api/bi_router.py
─────────────────────────────────
Business Intelligence (BI) analytics router.

Endpoints for BI metrics: trends, retention, performance, risk analysis.
"""
from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, Query

from app.api.schemas.common import ApiResponse, ErrorResponse
from app.modules.analytics.schemas.bi_schemas import (
    EnrollmentTrendDTO,
    RetentionMetricsDTO,
    InstructorPerformanceDTO,
    LevelRetentionFunnelDTO,
    InstructorValueMatrixDTO,
    ScheduleUtilizationDTO,
    FlightRiskStudentDTO,
    RetentionCohortDTO,
)
from app.modules.analytics.schemas.bi_views_schemas import (
    BiAttendanceRateDTO,
    BiAvgRevenuePerStudentDTO,
    BiBilledVsCollectedDTO,
    BiContractInstructorCostDTO,
    BiContractInstructorsIdleDTO,
    BiCoursePerformanceDTO,
    BiCurrentWaitDurationDTO,
    BiDemographicsCompletenessDTO,
    BiEnrollmentStatusDTO,
    BiFoundingCohortStatusDTO,
    BiGenderAgeBreakdownDTO,
    BiGroupsOverCapacityDTO,
    BiHeadcountByTypeDTO,
    BiInstructorLoadDTO,
    BiKpiHeaderDTO,
    BiMonthlyRevenueDTO,
    BiNewStudentsMonthlyDTO,
    BiPaymentCompletenessDTO,
    BiPaymentMethodMixDTO,
    BiWaitingConversionStatsDTO,
    BiWaitingListByMonthDTO,
    BiWaitingListSummaryDTO,
    BiWeeklyScheduleDTO,
)
from app.api.deps import require_admin
from app.modules.analytics.api.deps import get_bi_analytics_service
from app.modules.auth import User
from app.modules.analytics.services.bi_service import BIAnalyticsService

router = APIRouter(
    tags=["Analytics — BI"],
    responses={
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        403: {"model": ErrorResponse, "description": "Forbidden"},
        422: {"model": ErrorResponse, "description": "Validation Error"},
    }
)


@router.get(
    "/analytics/bi/enrollment-trend",
    response_model=ApiResponse[list[EnrollmentTrendDTO]],
    summary="Get enrollment trend over time",
)
def get_enrollment_trend(
    cutoff: Optional[date] = Query(None, description="Start date for trend (default: 90 days ago)"),
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    """Returns daily new enrollment counts over time."""
    return ApiResponse(data=svc.get_new_enrollments_trend(cutoff))


@router.get(
    "/analytics/bi/retention",
    response_model=ApiResponse[list[RetentionMetricsDTO]],
    summary="Get retention metrics by course",
)
def get_retention_metrics(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    """Returns enrollment retention/dropout rates per course."""
    return ApiResponse(data=svc.get_retention_metrics())


@router.get(
    "/analytics/bi/instructor-performance",
    response_model=ApiResponse[list[InstructorPerformanceDTO]],
    summary="Get instructor performance metrics",
)
def get_instructor_performance(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    """Returns group/student counts per instructor."""
    return ApiResponse(data=svc.get_instructor_performance())


@router.get(
    "/analytics/bi/retention-funnel",
    response_model=ApiResponse[list[LevelRetentionFunnelDTO]],
    summary="Get level retention funnel",
)
def get_level_retention_funnel(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    """Returns student counts per course/level showing progression funnel."""
    return ApiResponse(data=svc.get_level_retention_funnel())


@router.get(
    "/analytics/bi/instructor-value",
    response_model=ApiResponse[list[InstructorValueMatrixDTO]],
    summary="Get instructor value matrix",
)
def get_instructor_value_matrix(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    """Returns revenue and attendance correlation per instructor."""
    return ApiResponse(data=svc.get_instructor_value_matrix())


@router.get(
    "/analytics/bi/schedule-utilization",
    response_model=ApiResponse[list[ScheduleUtilizationDTO]],
    summary="Get schedule utilization",
)
def get_schedule_utilization(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    """Returns schedule slot utilization percentages."""
    return ApiResponse(data=svc.get_schedule_utilization())


@router.get(
    "/analytics/bi/flight-risk",
    response_model=ApiResponse[list[FlightRiskStudentDTO]],
    summary="Get flight-risk students",
)
def get_flight_risk_students(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    """Returns students likely to drop out based on attendance/debt patterns."""
    return ApiResponse(data=svc.get_flight_risk_students())



@router.get(
    "/analytics/bi/retention-analysis",
    response_model=ApiResponse[list[RetentionCohortDTO]],
    summary="Get cohort-based retention analysis",
)
def get_retention_analysis(
    months: int = Query(6, ge=1, le=12, description="Number of months for cohort analysis"),
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    """Returns cohort-based retention analysis showing student retention over time."""
    return ApiResponse(data=svc.get_retention_cohorts(months))


@router.get(
    "/analytics/bi/attendance-rate",
    response_model=ApiResponse[list[BiAttendanceRateDTO]],
    summary="Get BI attendance rate view",
)
def get_bi_attendance_rate(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    return ApiResponse(data=svc.get_bi_attendance_rate())


@router.get(
    "/analytics/bi/avg-revenue-per-student",
    response_model=ApiResponse[BiAvgRevenuePerStudentDTO],
    summary="Get BI avg revenue per student view",
)
def get_bi_avg_revenue_per_student(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    return ApiResponse(data=svc.get_bi_avg_revenue_per_student())


@router.get(
    "/analytics/bi/billed-vs-collected",
    response_model=ApiResponse[BiBilledVsCollectedDTO],
    summary="Get BI billed vs collected view",
)
def get_bi_billed_vs_collected(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    return ApiResponse(data=svc.get_bi_billed_vs_collected())


@router.get(
    "/analytics/bi/contract-instructor-cost",
    response_model=ApiResponse[list[BiContractInstructorCostDTO]],
    summary="Get BI contract instructor cost view",
)
def get_bi_contract_instructor_cost(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    return ApiResponse(data=svc.get_bi_contract_instructor_cost())


@router.get(
    "/analytics/bi/contract-instructors-idle",
    response_model=ApiResponse[list[BiContractInstructorsIdleDTO]],
    summary="Get BI contract instructors idle view",
)
def get_bi_contract_instructors_idle(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    return ApiResponse(data=svc.get_bi_contract_instructors_idle())


@router.get(
    "/analytics/bi/course-performance",
    response_model=ApiResponse[list[BiCoursePerformanceDTO]],
    summary="Get BI course performance view",
)
def get_bi_course_performance(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    return ApiResponse(data=svc.get_bi_course_performance())


@router.get(
    "/analytics/bi/current-wait-duration",
    response_model=ApiResponse[BiCurrentWaitDurationDTO],
    summary="Get BI current wait duration view",
)
def get_bi_current_wait_duration(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    return ApiResponse(data=svc.get_bi_current_wait_duration())


@router.get(
    "/analytics/bi/demographics-completeness",
    response_model=ApiResponse[BiDemographicsCompletenessDTO],
    summary="Get BI demographics completeness view",
)
def get_bi_demographics_completeness(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    return ApiResponse(data=svc.get_bi_demographics_completeness())


@router.get(
    "/analytics/bi/enrollment-status",
    response_model=ApiResponse[list[BiEnrollmentStatusDTO]],
    summary="Get BI enrollment status view",
)
def get_bi_enrollment_status(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    return ApiResponse(data=svc.get_bi_enrollment_status())


@router.get(
    "/analytics/bi/founding-cohort-status",
    response_model=ApiResponse[list[BiFoundingCohortStatusDTO]],
    summary="Get BI founding cohort status view",
)
def get_bi_founding_cohort_status(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    return ApiResponse(data=svc.get_bi_founding_cohort_status())


@router.get(
    "/analytics/bi/gender-age-breakdown",
    response_model=ApiResponse[list[BiGenderAgeBreakdownDTO]],
    summary="Get BI gender age breakdown view",
)
def get_bi_gender_age_breakdown(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    return ApiResponse(data=svc.get_bi_gender_age_breakdown())


@router.get(
    "/analytics/bi/groups-over-capacity",
    response_model=ApiResponse[list[BiGroupsOverCapacityDTO]],
    summary="Get BI groups over capacity view",
)
def get_bi_groups_over_capacity(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    return ApiResponse(data=svc.get_bi_groups_over_capacity())


@router.get(
    "/analytics/bi/headcount-by-type",
    response_model=ApiResponse[list[BiHeadcountByTypeDTO]],
    summary="Get BI headcount by type view",
)
def get_bi_headcount_by_type(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    return ApiResponse(data=svc.get_bi_headcount_by_type())


@router.get(
    "/analytics/bi/instructor-load",
    response_model=ApiResponse[list[BiInstructorLoadDTO]],
    summary="Get BI instructor load view",
)
def get_bi_instructor_load(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    return ApiResponse(data=svc.get_bi_instructor_load())


@router.get(
    "/analytics/bi/kpi-header",
    response_model=ApiResponse[BiKpiHeaderDTO],
    summary="Get BI kpi header view",
)
def get_bi_kpi_header(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    return ApiResponse(data=svc.get_bi_kpi_header())


@router.get(
    "/analytics/bi/monthly-revenue",
    response_model=ApiResponse[list[BiMonthlyRevenueDTO]],
    summary="Get BI monthly revenue view",
)
def get_bi_monthly_revenue(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    return ApiResponse(data=svc.get_bi_monthly_revenue())


@router.get(
    "/analytics/bi/new-students-monthly",
    response_model=ApiResponse[list[BiNewStudentsMonthlyDTO]],
    summary="Get BI new students monthly view",
)
def get_bi_new_students_monthly(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    return ApiResponse(data=svc.get_bi_new_students_monthly())


@router.get(
    "/analytics/bi/payment-completeness",
    response_model=ApiResponse[list[BiPaymentCompletenessDTO]],
    summary="Get BI payment completeness view",
)
def get_bi_payment_completeness(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    return ApiResponse(data=svc.get_bi_payment_completeness())


@router.get(
    "/analytics/bi/payment-method-mix",
    response_model=ApiResponse[list[BiPaymentMethodMixDTO]],
    summary="Get BI payment method mix view",
)
def get_bi_payment_method_mix(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    return ApiResponse(data=svc.get_bi_payment_method_mix())


@router.get(
    "/analytics/bi/waiting-conversion-stats",
    response_model=ApiResponse[BiWaitingConversionStatsDTO],
    summary="Get BI waiting conversion stats view",
)
def get_bi_waiting_conversion_stats(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    return ApiResponse(data=svc.get_bi_waiting_conversion_stats())


@router.get(
    "/analytics/bi/waiting-list-by-month",
    response_model=ApiResponse[list[BiWaitingListByMonthDTO]],
    summary="Get BI waiting list by month view",
)
def get_bi_waiting_list_by_month(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    return ApiResponse(data=svc.get_bi_waiting_list_by_month())


@router.get(
    "/analytics/bi/waiting-list-summary",
    response_model=ApiResponse[BiWaitingListSummaryDTO],
    summary="Get BI waiting list summary view",
)
def get_bi_waiting_list_summary(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    return ApiResponse(data=svc.get_bi_waiting_list_summary())


@router.get(
    "/analytics/bi/weekly-schedule",
    response_model=ApiResponse[list[BiWeeklyScheduleDTO]],
    summary="Get BI weekly schedule view",
)
def get_bi_weekly_schedule(
    _user: User = Depends(require_admin),
    svc: BIAnalyticsService = Depends(get_bi_analytics_service),
):
    return ApiResponse(data=svc.get_bi_weekly_schedule())
