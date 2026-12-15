"""
app/modules/analytics/api/financial_router.py
──────────────────────────────────────
Financial analytics router.

Endpoints for financial metrics: revenue, outstanding balances, debtors.
"""
from datetime import date
from fastapi import APIRouter, Depends, Query

from app.api.schemas.common import ApiResponse, ErrorResponse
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
from app.api.deps import require_admin
from app.modules.analytics.api.deps import get_financial_analytics_service
from app.modules.auth import User
from app.modules.analytics.services.financial_service import FinancialAnalyticsService

router = APIRouter(
    tags=["Analytics — Financial"],
    responses={
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        403: {"model": ErrorResponse, "description": "Forbidden"},
        422: {"model": ErrorResponse, "description": "Validation Error"},
    }
)


@router.get(
    "/analytics/finance/revenue-by-date",
    response_model=ApiResponse[list[RevenueByDateDTO]],
    summary="Get revenue breakdown by date",
)
def get_revenue_by_date(
    start: date = Query(..., description="Start date (YYYY-MM-DD)"),
    end: date = Query(..., description="End date (YYYY-MM-DD)"),
    _user: User = Depends(require_admin),
    svc: FinancialAnalyticsService = Depends(get_financial_analytics_service),
):
    """Returns daily revenue totals within the specified date range."""
    return ApiResponse(data=svc.get_revenue_by_date(start, end))


@router.get(
    "/analytics/finance/revenue-by-method",
    response_model=ApiResponse[list[RevenueByMethodDTO]],
    summary="Get revenue breakdown by payment method",
)
def get_revenue_by_method(
    start: date = Query(..., description="Start date (YYYY-MM-DD)"),
    end: date = Query(..., description="End date (YYYY-MM-DD)"),
    _user: User = Depends(require_admin),
    svc: FinancialAnalyticsService = Depends(get_financial_analytics_service),
):
    """Returns revenue totals grouped by payment method within the date range."""
    return ApiResponse(data=svc.get_revenue_by_method(start, end))


@router.get(
    "/analytics/finance/outstanding-by-group",
    response_model=ApiResponse[list[OutstandingByGroupDTO]],
    summary="Get outstanding balances by group",
)
def get_outstanding_by_group(
    _user: User = Depends(require_admin),
    svc: FinancialAnalyticsService = Depends(get_financial_analytics_service),
):
    """Returns outstanding balance totals grouped by academic group."""
    return ApiResponse(data=svc.get_outstanding_by_group())


@router.get(
    "/analytics/finance/top-debtors",
    response_model=ApiResponse[list[TopDebtorDTO]],
    summary="Get top debtors",
)
def get_top_debtors(
    limit: int = Query(15, ge=1, le=100, description="Number of results to return"),
    _user: User = Depends(require_admin),
    svc: FinancialAnalyticsService = Depends(get_financial_analytics_service),
):
    """Returns students with highest outstanding balances."""
    return ApiResponse(data=svc.get_top_debtors(limit))


@router.get(
    "/analytics/finance/revenue-metrics",
    response_model=ApiResponse[RevenueMetricsDTO],
    summary="Get extended revenue metrics with trend analysis",
)
def get_revenue_metrics(
    months: int = Query(6, ge=1, le=24, description="Number of months to analyze"),
    _user: User = Depends(require_admin),
    svc: FinancialAnalyticsService = Depends(get_financial_analytics_service),
):
    """Returns extended revenue metrics including trend analysis and monthly breakdown."""
    return ApiResponse(data=svc.get_revenue_metrics(months))


@router.get(
    "/analytics/finance/revenue-forecast",
    response_model=ApiResponse[list[RevenueForecastDTO]],
    summary="Get revenue forecast for future months",
)
def get_revenue_forecast(
    months_ahead: int = Query(3, ge=1, le=12, description="Number of months to forecast"),
    _user: User = Depends(require_admin),
    svc: FinancialAnalyticsService = Depends(get_financial_analytics_service),
):
    """Returns revenue forecast for future months based on historical trends."""
    return ApiResponse(data=svc.get_revenue_forecast(months_ahead))


@router.get(
    "/analytics/finance/summary",
    response_model=ApiResponse[FinanceSummaryDTO],
    summary="Get finance summary view",
)
def get_finance_summary(
    _user: User = Depends(require_admin),
    svc: FinancialAnalyticsService = Depends(get_financial_analytics_service),
):
    return ApiResponse(data=svc.get_finance_summary())


@router.get(
    "/analytics/finance/outstanding-balances",
    response_model=ApiResponse[list[FinanceOutstandingBalancesDTO]],
    summary="Get finance outstanding balances view",
)
def get_finance_outstanding_balances(
    _user: User = Depends(require_admin),
    svc: FinancialAnalyticsService = Depends(get_financial_analytics_service),
):
    return ApiResponse(data=svc.get_finance_outstanding_balances())


@router.get(
    "/analytics/finance/monthly-revenue",
    response_model=ApiResponse[list[FinanceMonthlyRevenueDTO]],
    summary="Get finance monthly revenue view",
)
def get_finance_monthly_revenue(
    _user: User = Depends(require_admin),
    svc: FinancialAnalyticsService = Depends(get_financial_analytics_service),
):
    return ApiResponse(data=svc.get_finance_monthly_revenue())


@router.get(
    "/analytics/finance/revenue-by-course",
    response_model=ApiResponse[list[FinanceRevenueByCourseDTO]],
    summary="Get finance revenue by course view",
)
def get_finance_revenue_by_course(
    _user: User = Depends(require_admin),
    svc: FinancialAnalyticsService = Depends(get_financial_analytics_service),
):
    return ApiResponse(data=svc.get_finance_revenue_by_course())


@router.get(
    "/analytics/finance/collection-rate-by-group",
    response_model=ApiResponse[list[FinanceCollectionRateByGroupDTO]],
    summary="Get finance collection rate by group view",
)
def get_finance_collection_rate_by_group(
    _user: User = Depends(require_admin),
    svc: FinancialAnalyticsService = Depends(get_financial_analytics_service),
):
    return ApiResponse(data=svc.get_finance_collection_rate_by_group())


@router.get(
    "/analytics/finance/payment-method-breakdown",
    response_model=ApiResponse[list[FinancePaymentMethodBreakdownDTO]],
    summary="Get finance payment method breakdown view",
)
def get_finance_payment_method_breakdown(
    _user: User = Depends(require_admin),
    svc: FinancialAnalyticsService = Depends(get_financial_analytics_service),
):
    return ApiResponse(data=svc.get_finance_payment_method_breakdown())


@router.get(
    "/analytics/finance/contract-instructor-costs",
    response_model=ApiResponse[list[FinanceContractInstructorCostsDTO]],
    summary="Get finance contract instructor costs view",
)
def get_finance_contract_instructor_costs(
    _user: User = Depends(require_admin),
    svc: FinancialAnalyticsService = Depends(get_financial_analytics_service),
):
    return ApiResponse(data=svc.get_finance_contract_instructor_costs())


@router.get(
    "/analytics/finance/part-time-group-allocation",
    response_model=ApiResponse[list[FinancePartTimeGroupAllocationDTO]],
    summary="Get finance part time group allocation view",
)
def get_finance_part_time_group_allocation(
    _user: User = Depends(require_admin),
    svc: FinancialAnalyticsService = Depends(get_financial_analytics_service),
):
    return ApiResponse(data=svc.get_finance_part_time_group_allocation())


@router.get(
    "/analytics/finance/total-payroll-vs-revenue",
    response_model=ApiResponse[list[FinanceTotalPayrollVsRevenueDTO]],
    summary="Get finance total payroll vs revenue view",
)
def get_finance_total_payroll_vs_revenue(
    _user: User = Depends(require_admin),
    svc: FinancialAnalyticsService = Depends(get_financial_analytics_service),
):
    return ApiResponse(data=svc.get_finance_total_payroll_vs_revenue())


@router.get(
    "/analytics/finance/discount-impact",
    response_model=ApiResponse[list[FinanceDiscountImpactDTO]],
    summary="Get finance discount impact view",
)
def get_finance_discount_impact(
    _user: User = Depends(require_admin),
    svc: FinancialAnalyticsService = Depends(get_financial_analytics_service),
):
    return ApiResponse(data=svc.get_finance_discount_impact())


@router.get(
    "/analytics/finance/high-risk-balances",
    response_model=ApiResponse[list[FinanceHighRiskBalancesDTO]],
    summary="Get finance high risk balances view",
)
def get_finance_high_risk_balances(
    _user: User = Depends(require_admin),
    svc: FinancialAnalyticsService = Depends(get_financial_analytics_service),
):
    return ApiResponse(data=svc.get_finance_high_risk_balances())


@router.get(
    "/analytics/finance/group-revenue-summary",
    response_model=ApiResponse[list[FinanceGroupRevenueSummaryDTO]],
    summary="Get finance group revenue summary view",
)
def get_finance_group_revenue_summary(
    _user: User = Depends(require_admin),
    svc: FinancialAnalyticsService = Depends(get_financial_analytics_service),
):
    return ApiResponse(data=svc.get_finance_group_revenue_summary())


@router.get(
    "/analytics/finance/waiting-list-revenue-potential",
    response_model=ApiResponse[list[FinanceWaitingListRevenuePotentialDTO]],
    summary="Get finance waiting list revenue potential view",
)
def get_finance_waiting_list_revenue_potential(
    _user: User = Depends(require_admin),
    svc: FinancialAnalyticsService = Depends(get_financial_analytics_service),
):
    return ApiResponse(data=svc.get_finance_waiting_list_revenue_potential())
