"""
app/modules/analytics/schemas/__init__.py
─────────────────────────────────────────
Exports all Analytics data transfer objects.
"""

from .financial_schemas import (
    RevenueByDateDTO,
    RevenueByMethodDTO,
    OutstandingByGroupDTO,
    TopDebtorDTO,
    RevenueMetricsDTO,
    RevenueForecastDTO,
)
from .finance_views_schemas import (
    FinanceSummaryDTO,
    FinanceOutstandingBalancesDTO,
    FinanceMonthlyRevenueDTO,
    FinanceRevenueByCourseDTO,
    FinanceCollectionRateByGroupDTO,
    FinancePaymentMethodBreakdownDTO,
    FinanceContractInstructorCostsDTO,
    FinancePartTimeGroupAllocationDTO,
    FinanceTotalPayrollVsRevenueDTO,
    FinanceDiscountImpactDTO,
    FinanceHighRiskBalancesDTO,
    FinanceGroupRevenueSummaryDTO,
    FinanceWaitingListRevenuePotentialDTO,
)
from .bi_views_schemas import (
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
from .academic_schemas import (
    TodaySessionDTO,
    UnpaidAttendeeDTO,
    AttendanceHeatmapRowDTO,
    StudentProgressDTO,
    CourseCompletionDTO,
)
from .competition_schemas import (
    CompetitionFeeSummaryDTO,
)
from .bi_schemas import (
    EnrollmentTrendDTO,
    RetentionMetricsDTO,
    InstructorPerformanceDTO,
    LevelRetentionFunnelDTO,
    InstructorValueMatrixDTO,
    ScheduleUtilizationDTO,
    FlightRiskStudentDTO,
    RetentionCohortDTO,
)
from .dashboard_schemas import (
    GroupSessionInfoDTO,
    GroupMetadataResultDTO,
    InstructorInfoDTO,
    GroupInfoDTO,
    AttendanceRecordDTO,
    SessionWithAttendanceDTO,
    TodaySessionDTO as DashboardTodaySessionDTO,
    CurrentLevelDTO,
    ScheduledGroupDTO,
    DashboardSummaryDTO as DashboardOverviewSummaryDTO,
    DashboardDailyOverviewDTO,
    StudentRosterDTO,
)

__all__ = [
    # BI views
    "BiAttendanceRateDTO",
    "BiAvgRevenuePerStudentDTO",
    "BiBilledVsCollectedDTO",
    "BiContractInstructorCostDTO",
    "BiContractInstructorsIdleDTO",
    "BiCoursePerformanceDTO",
    "BiCurrentWaitDurationDTO",
    "BiDemographicsCompletenessDTO",
    "BiEnrollmentStatusDTO",
    "BiFoundingCohortStatusDTO",
    "BiGenderAgeBreakdownDTO",
    "BiGroupsOverCapacityDTO",
    "BiHeadcountByTypeDTO",
    "BiInstructorLoadDTO",
    "BiKpiHeaderDTO",
    "BiMonthlyRevenueDTO",
    "BiNewStudentsMonthlyDTO",
    "BiPaymentCompletenessDTO",
    "BiPaymentMethodMixDTO",
    "BiWaitingConversionStatsDTO",
    "BiWaitingListByMonthDTO",
    "BiWaitingListSummaryDTO",
    "BiWeeklyScheduleDTO",
    # Finance views
    "FinanceSummaryDTO",
    "FinanceOutstandingBalancesDTO",
    "FinanceMonthlyRevenueDTO",
    "FinanceRevenueByCourseDTO",
    "FinanceCollectionRateByGroupDTO",
    "FinancePaymentMethodBreakdownDTO",
    "FinanceContractInstructorCostsDTO",
    "FinancePartTimeGroupAllocationDTO",
    "FinanceTotalPayrollVsRevenueDTO",
    "FinanceDiscountImpactDTO",
    "FinanceHighRiskBalancesDTO",
    "FinanceGroupRevenueSummaryDTO",
    "FinanceWaitingListRevenuePotentialDTO",
    # Financial
    "RevenueByDateDTO",
    "RevenueByMethodDTO",
    "OutstandingByGroupDTO",
    "TopDebtorDTO",
    "RevenueMetricsDTO",
    "RevenueForecastDTO",

    # Academic
    "TodaySessionDTO",
    "UnpaidAttendeeDTO",
    "AttendanceHeatmapRowDTO",
    "StudentProgressDTO",
    "CourseCompletionDTO",

    # Competition
    "CompetitionFeeSummaryDTO",

    # BI
    "EnrollmentTrendDTO",
    "RetentionMetricsDTO",
    "InstructorPerformanceDTO",
    "LevelRetentionFunnelDTO",
    "InstructorValueMatrixDTO",
    "ScheduleUtilizationDTO",
    "FlightRiskStudentDTO",
    "RetentionCohortDTO",

    # Dashboard
    "GroupSessionInfoDTO",
    "GroupMetadataResultDTO",
    "InstructorInfoDTO",
    "GroupInfoDTO",
    "AttendanceRecordDTO",
    "SessionWithAttendanceDTO",
    "DashboardTodaySessionDTO",
    "CurrentLevelDTO",
    "ScheduledGroupDTO",
    "DashboardOverviewSummaryDTO",
    "DashboardDailyOverviewDTO",
    "StudentRosterDTO",
]
