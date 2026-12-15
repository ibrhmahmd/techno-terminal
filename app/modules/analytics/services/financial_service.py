"""
app/modules/analytics/services/financial_service.py
───────────────────────────────────────────────────
Domain service for financial analytics.
"""

from datetime import date
from app.shared.exceptions import NotFoundError, ValidationError
from app.db.uow import UnitOfWork
from app.modules.analytics.repositories.financial_repository import FinancialRepository
from app.modules.analytics.repositories.finance_views_repository import FinanceViewsRepository
from app.modules.analytics.schemas import (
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
    RevenueByDateDTO,
    RevenueByMethodDTO,
    OutstandingByGroupDTO,
    TopDebtorDTO,
    RevenueMetricsDTO,
    RevenueForecastDTO,
)


class FinancialAnalyticsService:
    """Service handling financial metrics and revenue reporting."""

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow
        self._repo = FinancialRepository(uow.session)
        self._finance_views = FinanceViewsRepository(uow.session)

    @staticmethod
    def _check_range(start: date, end: date) -> None:
        if end < start:
            raise ValidationError("start date must not be after end date")
        if (end - start).days > 365:
            raise ValidationError("Date range cannot exceed 365 days")

    def get_revenue_by_date(self, start: date, end: date) -> list[RevenueByDateDTO]:
        self._check_range(start, end)
        return self._repo.get_revenue_by_date(start, end)

    def get_revenue_by_method(self, start: date, end: date) -> list[RevenueByMethodDTO]:
        self._check_range(start, end)
        return self._repo.get_revenue_by_method(start, end)

    def get_outstanding_by_group(self) -> list[OutstandingByGroupDTO]:
        return self._repo.get_outstanding_by_group()

    def get_top_debtors(self, limit: int = 15) -> list[TopDebtorDTO]:
        return self._repo.get_top_debtors(limit)

    def get_revenue_metrics(self, months: int = 6) -> RevenueMetricsDTO:
        """Get extended revenue metrics with trend analysis."""
        return self._repo.get_revenue_metrics(months)

    def get_revenue_forecast(self, months_ahead: int = 3) -> list[RevenueForecastDTO]:
        """Get revenue forecast for future months."""
        return self._repo.get_revenue_forecast(months_ahead)

    def get_finance_summary(self) -> FinanceSummaryDTO:
        row = self._finance_views.get_summary()
        if row is None:
            raise NotFoundError("Finance summary view returned no row")
        return row

    def get_finance_outstanding_balances(self) -> list[FinanceOutstandingBalancesDTO]:
        return self._finance_views.get_outstanding_balances()

    def get_finance_monthly_revenue(self) -> list[FinanceMonthlyRevenueDTO]:
        return self._finance_views.get_monthly_revenue()

    def get_finance_revenue_by_course(self) -> list[FinanceRevenueByCourseDTO]:
        return self._finance_views.get_revenue_by_course()

    def get_finance_collection_rate_by_group(self) -> list[FinanceCollectionRateByGroupDTO]:
        return self._finance_views.get_collection_rate_by_group()

    def get_finance_payment_method_breakdown(self) -> list[FinancePaymentMethodBreakdownDTO]:
        return self._finance_views.get_payment_method_breakdown()

    def get_finance_contract_instructor_costs(self) -> list[FinanceContractInstructorCostsDTO]:
        return self._finance_views.get_contract_instructor_costs()

    def get_finance_part_time_group_allocation(self) -> list[FinancePartTimeGroupAllocationDTO]:
        return self._finance_views.get_part_time_group_allocation()

    def get_finance_total_payroll_vs_revenue(self) -> list[FinanceTotalPayrollVsRevenueDTO]:
        return self._finance_views.get_total_payroll_vs_revenue()

    def get_finance_discount_impact(self) -> list[FinanceDiscountImpactDTO]:
        return self._finance_views.get_discount_impact()

    def get_finance_high_risk_balances(self) -> list[FinanceHighRiskBalancesDTO]:
        return self._finance_views.get_high_risk_balances()

    def get_finance_group_revenue_summary(self) -> list[FinanceGroupRevenueSummaryDTO]:
        return self._finance_views.get_group_revenue_summary()

    def get_finance_waiting_list_revenue_potential(self) -> list[FinanceWaitingListRevenuePotentialDTO]:
        return self._finance_views.get_waiting_list_revenue_potential()
