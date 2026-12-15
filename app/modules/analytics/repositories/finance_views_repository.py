"""
app/modules/analytics/repositories/finance_views_repository.py
──────────────────────────────────────────────────────────────
Plain reads of the v_finance_* views; one method per view, no business logic.
"""

from sqlalchemy import text
from sqlmodel import Session
from app.modules.analytics.schemas.finance_views_schemas import (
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


class FinanceViewsRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_summary(self) -> FinanceSummaryDTO | None:
        row = self._session.execute(text("SELECT revenue_this_month, total_net_revenue, ar_enrollment_count, ar_total_owed, high_risk_count, high_risk_total_owed, discounts_this_month, active_contract_payroll, waiting_list_potential FROM v_finance_summary")).first()
        return FinanceSummaryDTO(**row._mapping) if row else None

    def get_outstanding_balances(self) -> list[FinanceOutstandingBalancesDTO]:
        stmt = text("""
            SELECT student_id,
                student_name,
                phone,
                enrollment_id,
                group_name,
                course_name,
                level_number,
                enrollment_status,
                amount_due,
                discount_applied,
                net_due,
                total_paid,
                balance_owed,
                enrolled_at,
                days_since_enrollment
            FROM v_finance_outstanding_balances
            ORDER BY student_id, enrollment_id
        """)
        return [FinanceOutstandingBalancesDTO(**r._mapping) for r in self._session.execute(stmt).all()]

    def get_monthly_revenue(self) -> list[FinanceMonthlyRevenueDTO]:
        stmt = text("""
            SELECT month,
                receipt_count,
                payment_line_count,
                gross_collected,
                total_refunded,
                total_charged,
                net_revenue
            FROM v_finance_monthly_revenue
            ORDER BY month
        """)
        return [FinanceMonthlyRevenueDTO(**r._mapping) for r in self._session.execute(stmt).all()]

    def get_revenue_by_course(self) -> list[FinanceRevenueByCourseDTO]:
        stmt = text("""
            SELECT course_id,
                course_name,
                enrollment_count,
                total_billed,
                total_discounts,
                net_billed,
                net_collected,
                outstanding,
                collection_rate_pct
            FROM v_finance_revenue_by_course
            ORDER BY course_id
        """)
        return [FinanceRevenueByCourseDTO(**r._mapping) for r in self._session.execute(stmt).all()]

    def get_collection_rate_by_group(self) -> list[FinanceCollectionRateByGroupDTO]:
        stmt = text("""
            SELECT group_id,
                group_name,
                course_name,
                group_status,
                active_enrollments,
                total_net_due,
                total_collected,
                total_outstanding,
                collection_rate_pct
            FROM v_finance_collection_rate_by_group
            ORDER BY group_id
        """)
        return [FinanceCollectionRateByGroupDTO(**r._mapping) for r in self._session.execute(stmt).all()]

    def get_payment_method_breakdown(self) -> list[FinancePaymentMethodBreakdownDTO]:
        stmt = text("""
            SELECT month,
                payment_method,
                receipt_count,
                amount_collected
            FROM v_finance_payment_method_breakdown
            ORDER BY month, payment_method
        """)
        return [FinancePaymentMethodBreakdownDTO(**r._mapping) for r in self._session.execute(stmt).all()]

    def get_contract_instructor_costs(self) -> list[FinanceContractInstructorCostsDTO]:
        stmt = text("""
            SELECT group_level_id,
                course_name,
                group_name,
                level_number,
                level_status,
                effective_from,
                effective_to,
                instructor_name,
                contract_percentage,
                revenue_collected,
                instructor_cost,
                net_after_instructor
            FROM v_finance_contract_instructor_costs
            ORDER BY group_level_id, instructor_name
        """)
        return [FinanceContractInstructorCostsDTO(**r._mapping) for r in self._session.execute(stmt).all()]

    def get_part_time_group_allocation(self) -> list[FinancePartTimeGroupAllocationDTO]:
        stmt = text("""
            SELECT employee_id,
                instructor_name,
                monthly_salary,
                group_id,
                group_name,
                course_name,
                level_number,
                level_status,
                sessions_planned,
                effective_from,
                effective_to,
                enrolled_students,
                round_revenue
            FROM v_finance_part_time_group_allocation
            ORDER BY employee_id, group_id, level_number
        """)
        return [FinancePartTimeGroupAllocationDTO(**r._mapping) for r in self._session.execute(stmt).all()]

    def get_total_payroll_vs_revenue(self) -> list[FinanceTotalPayrollVsRevenueDTO]:
        stmt = text("""
            SELECT month,
                net_revenue,
                contract_instructor_cost,
                fixed_staff_cost,
                total_known_cost,
                estimated_profit
            FROM v_finance_total_payroll_vs_revenue
            ORDER BY month
        """)
        return [FinanceTotalPayrollVsRevenueDTO(**r._mapping) for r in self._session.execute(stmt).all()]

    def get_discount_impact(self) -> list[FinanceDiscountImpactDTO]:
        stmt = text("""
            SELECT month,
                course_name,
                total_enrollments,
                discounted_enrollments,
                gross_billed,
                total_discount_given,
                discount_rate_pct,
                net_after_discount
            FROM v_finance_discount_impact
            ORDER BY month, course_name
        """)
        return [FinanceDiscountImpactDTO(**r._mapping) for r in self._session.execute(stmt).all()]

    def get_high_risk_balances(self) -> list[FinanceHighRiskBalancesDTO]:
        stmt = text("""
            SELECT student_id,
                student_name,
                phone,
                enrollment_id,
                group_name,
                course_name,
                level_number,
                enrolled_at,
                days_overdue,
                amount_due,
                discount_applied,
                net_due,
                total_paid,
                balance_owed,
                aging_bucket
            FROM v_finance_high_risk_balances
            ORDER BY student_id, enrollment_id
        """)
        return [FinanceHighRiskBalancesDTO(**r._mapping) for r in self._session.execute(stmt).all()]

    def get_group_revenue_summary(self) -> list[FinanceGroupRevenueSummaryDTO]:
        stmt = text("""
            SELECT group_id,
                group_name,
                course_name,
                group_status,
                total_enrollments,
                active_enrollments,
                dropped_enrollments,
                transferred_enrollments,
                gross_billed,
                discounts_given,
                net_billed,
                net_collected,
                outstanding
            FROM v_finance_group_revenue_summary
            ORDER BY group_id
        """)
        return [FinanceGroupRevenueSummaryDTO(**r._mapping) for r in self._session.execute(stmt).all()]

    def get_waiting_list_revenue_potential(self) -> list[FinanceWaitingListRevenuePotentialDTO]:
        stmt = text("""
            SELECT course_id,
                course_name,
                waiting_students,
                avg_enrollment_fee,
                potential_revenue_egp
            FROM v_finance_waiting_list_revenue_potential
            ORDER BY course_id
        """)
        return [FinanceWaitingListRevenuePotentialDTO(**r._mapping) for r in self._session.execute(stmt).all()]
