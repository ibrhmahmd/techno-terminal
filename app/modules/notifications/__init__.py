"""
app/modules/notifications/__init__.py
─────────────────────────────────────
Notifications Module Facade (ADR-0003)

Other modules must import Notifications ONLY via this facade, except
app.modules.notifications.models which anyone may import (ADR-0004).

Exports:
- Models: NotificationTemplate, NotificationLog
- Adapter factories (for create_app() wiring, ADR-0007): get_auth_notifier,
  get_enrollment_notifier, get_competition_notifier, get_payment_notifier,
  get_task_notifier
- Services: ReportDeliveryService (sends a report and keeps the delivery ledger; the
  report content is built by analytics), SafeHtml (marks trusted HTML in template variables)
- DTOs: PreparedReportDelivery, ReportDeliveryResult
- Dependency factory for analytics routes: get_report_delivery_service
"""

from app.modules.notifications.models.notification_template import NotificationTemplate
from app.modules.notifications.models.notification_log import NotificationLog
from app.modules.notifications.schemas.report_delivery import ReportDeliveryResult
from app.modules.notifications.services.report_delivery_service import (
    PreparedReportDelivery,
    ReportDeliveryService,
)
from app.modules.notifications.services.safe_html import SafeHtml
from app.modules.notifications.api.deps import get_report_delivery_service
from app.modules.notifications.adapters import (
    get_auth_notifier,
    get_competition_notifier,
    get_enrollment_notifier,
    get_payment_notifier,
    get_task_notifier,
)

__all__ = [
    "NotificationTemplate",
    "NotificationLog",
    "PreparedReportDelivery",
    "ReportDeliveryResult",
    "ReportDeliveryService",
    "SafeHtml",
    "get_report_delivery_service",
    "get_auth_notifier",
    "get_competition_notifier",
    "get_enrollment_notifier",
    "get_payment_notifier",
    "get_task_notifier",
]
