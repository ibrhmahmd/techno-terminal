"""
app/modules/analytics/__init__.py
─────────────────────────────────
Analytics Module Facade (ADR-0003). Analytics sits at the top of the module order and owns
no tables. Its use cases only read, except BusinessReportService, which builds the business
reports and hands them to notifications' ReportDeliveryService (that service writes
notifications' own delivery ledger).

Exports the five analytics service classes and BusinessReportService; nothing else in the
module is meant to be imported from outside.
"""

from app.modules.analytics.services.academic_service import AcademicAnalyticsService
from app.modules.analytics.services.bi_service import BIAnalyticsService
from app.modules.analytics.services.business_report_service import BusinessReportService
from app.modules.analytics.services.competition_service import CompetitionAnalyticsService
from app.modules.analytics.services.dashboard_service import DashboardService
from app.modules.analytics.services.financial_service import FinancialAnalyticsService

__all__ = [
    "AcademicAnalyticsService",
    "BIAnalyticsService",
    "BusinessReportService",
    "CompetitionAnalyticsService",
    "DashboardService",
    "FinancialAnalyticsService",
]
