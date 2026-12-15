"""
app/modules/analytics/services/bi_service.py
────────────────────────────────────────────
Domain service for Business Intelligence (BI) analytics.
"""

from datetime import date, timedelta
from app.shared.datetime_utils import cairo_today
from app.shared.exceptions import NotFoundError
from app.db.uow import UnitOfWork
from app.modules.analytics.repositories.bi_repository import BiRepository
from app.modules.analytics.repositories.bi_views_repository import BiViewsRepository
from app.modules.analytics.schemas import (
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
    EnrollmentTrendDTO,
    RetentionMetricsDTO,
    InstructorPerformanceDTO,
    LevelRetentionFunnelDTO,
    InstructorValueMatrixDTO,
    ScheduleUtilizationDTO,
    FlightRiskStudentDTO,
    RetentionCohortDTO,
)


class BIAnalyticsService:
    """Service handling high-level business intelligence, trends, and risk analysis."""

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow
        self._repo = BiRepository(uow.session)
        self._bi_views = BiViewsRepository(uow.session)

    def get_new_enrollments_trend(self, cutoff_date: date | None = None) -> list[EnrollmentTrendDTO]:
        """Get enrollment trend. Defaults to 90 days ago if cutoff not provided."""
        if cutoff_date is None:
            cutoff_date = cairo_today() - timedelta(days=90)
        return self._repo.get_new_enrollments_trend(cutoff_date)

    def get_retention_metrics(self) -> list[RetentionMetricsDTO]:
        return self._repo.get_retention_metrics()

    def get_instructor_performance(self) -> list[InstructorPerformanceDTO]:
        return self._repo.get_instructor_performance()

    def get_level_retention_funnel(self) -> list[LevelRetentionFunnelDTO]:
        return self._repo.get_level_retention_funnel()

    def get_instructor_value_matrix(self) -> list[InstructorValueMatrixDTO]:
        return self._repo.get_instructor_value_matrix()

    def get_schedule_utilization(self) -> list[ScheduleUtilizationDTO]:
        return self._repo.get_schedule_utilization()

    def get_flight_risk_students(self) -> list[FlightRiskStudentDTO]:
        return self._repo.get_flight_risk_students()

    def get_retention_cohorts(self, months: int = 6) -> list[RetentionCohortDTO]:
        """Get cohort-based retention analysis."""
        return self._repo.get_retention_cohorts(months)

    def get_bi_attendance_rate(self) -> list[BiAttendanceRateDTO]:
        return self._bi_views.get_attendance_rate()

    def get_bi_avg_revenue_per_student(self) -> BiAvgRevenuePerStudentDTO:
        row = self._bi_views.get_avg_revenue_per_student()
        if row is None:
            raise NotFoundError("BI avg revenue per student view returned no row")
        return row

    def get_bi_billed_vs_collected(self) -> BiBilledVsCollectedDTO:
        row = self._bi_views.get_billed_vs_collected()
        if row is None:
            raise NotFoundError("BI billed vs collected view returned no row")
        return row

    def get_bi_contract_instructor_cost(self) -> list[BiContractInstructorCostDTO]:
        return self._bi_views.get_contract_instructor_cost()

    def get_bi_contract_instructors_idle(self) -> list[BiContractInstructorsIdleDTO]:
        return self._bi_views.get_contract_instructors_idle()

    def get_bi_course_performance(self) -> list[BiCoursePerformanceDTO]:
        return self._bi_views.get_course_performance()

    def get_bi_current_wait_duration(self) -> BiCurrentWaitDurationDTO:
        row = self._bi_views.get_current_wait_duration()
        if row is None:
            raise NotFoundError("BI current wait duration view returned no row")
        return row

    def get_bi_demographics_completeness(self) -> BiDemographicsCompletenessDTO:
        row = self._bi_views.get_demographics_completeness()
        if row is None:
            raise NotFoundError("BI demographics completeness view returned no row")
        return row

    def get_bi_enrollment_status(self) -> list[BiEnrollmentStatusDTO]:
        return self._bi_views.get_enrollment_status()

    def get_bi_founding_cohort_status(self) -> list[BiFoundingCohortStatusDTO]:
        return self._bi_views.get_founding_cohort_status()

    def get_bi_gender_age_breakdown(self) -> list[BiGenderAgeBreakdownDTO]:
        return self._bi_views.get_gender_age_breakdown()

    def get_bi_groups_over_capacity(self) -> list[BiGroupsOverCapacityDTO]:
        return self._bi_views.get_groups_over_capacity()

    def get_bi_headcount_by_type(self) -> list[BiHeadcountByTypeDTO]:
        return self._bi_views.get_headcount_by_type()

    def get_bi_instructor_load(self) -> list[BiInstructorLoadDTO]:
        return self._bi_views.get_instructor_load()

    def get_bi_kpi_header(self) -> BiKpiHeaderDTO:
        row = self._bi_views.get_kpi_header()
        if row is None:
            raise NotFoundError("BI kpi header view returned no row")
        return row

    def get_bi_monthly_revenue(self) -> list[BiMonthlyRevenueDTO]:
        return self._bi_views.get_monthly_revenue()

    def get_bi_new_students_monthly(self) -> list[BiNewStudentsMonthlyDTO]:
        return self._bi_views.get_new_students_monthly()

    def get_bi_payment_completeness(self) -> list[BiPaymentCompletenessDTO]:
        return self._bi_views.get_payment_completeness()

    def get_bi_payment_method_mix(self) -> list[BiPaymentMethodMixDTO]:
        return self._bi_views.get_payment_method_mix()

    def get_bi_waiting_conversion_stats(self) -> BiWaitingConversionStatsDTO:
        row = self._bi_views.get_waiting_conversion_stats()
        if row is None:
            raise NotFoundError("BI waiting conversion stats view returned no row")
        return row

    def get_bi_waiting_list_by_month(self) -> list[BiWaitingListByMonthDTO]:
        return self._bi_views.get_waiting_list_by_month()

    def get_bi_waiting_list_summary(self) -> BiWaitingListSummaryDTO:
        row = self._bi_views.get_waiting_list_summary()
        if row is None:
            raise NotFoundError("BI waiting list summary view returned no row")
        return row

    def get_bi_weekly_schedule(self) -> list[BiWeeklyScheduleDTO]:
        return self._bi_views.get_weekly_schedule()
