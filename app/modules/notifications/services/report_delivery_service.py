"""
app/modules/notifications/services/report_delivery_service.py
─────────────────────────────────────────────────────────────
Sends report emails and keeps the delivery ledger. The report content (figures,
HTML variables, PDF) is built by the analytics module.
"""
from datetime import date
from typing import Optional
import asyncio
import logging

from pydantic import BaseModel, ConfigDict, SkipValidation

from app.modules.notifications.services.base_notification_service import BaseNotificationService
from app.modules.notifications.interfaces.i_report_delivery_ledger import (
    ReportDeliveryLedgerInterface,
)
from app.modules.notifications.models.notification_template import NotificationTemplate
from app.modules.notifications.repositories.notification_repository import NotificationRepository
from app.modules.notifications.repositories.report_delivery_ledger import SqlReportDeliveryLedger
from app.modules.notifications.schemas.report_delivery import ReportDeliveryResult


logger = logging.getLogger(__name__)


class PreparedReportDelivery(BaseModel):
    """Template and recipients of a report that is configured, active and has recipients."""
    model_config = ConfigDict(arbitrary_types_allowed=True)

    # SkipValidation: tests hand in plain attribute fakes instead of table rows.
    template: SkipValidation[NotificationTemplate]
    recipients: list[tuple[str, int, str]]


class ReportDeliveryService(BaseNotificationService):
    """Handles: delivery of the daily, weekly and monthly business reports."""

    def __init__(
        self,
        repo: NotificationRepository,
        ledger: Optional[ReportDeliveryLedgerInterface] = None,
    ):
        super().__init__(repo)
        self._ledger: ReportDeliveryLedgerInterface = (
            ledger if ledger is not None else SqlReportDeliveryLedger()
        )

    def prepare(
        self, report_type: str, period_start: date
    ) -> ReportDeliveryResult | PreparedReportDelivery:
        """Blocking half: template and recipient checks. Run off the event loop."""
        template = self._get_template_by_name(report_type)
        if not template:
            logger.warning(f"{report_type} template not found - report is not configured.")
            return ReportDeliveryResult(
                report_type=report_type,
                period_start=period_start,
                outcome="not_configured",
            )

        # Get notification recipients (fallback handled automatically by base service)
        recipients = self._resolve_notification_recipients(report_type)
        if not template.is_active or not recipients:
            return ReportDeliveryResult(
                report_type=report_type,
                period_start=period_start,
                outcome="disabled",
            )

        return PreparedReportDelivery(template=template, recipients=recipients)

    async def deliver(
        self,
        prepared: PreparedReportDelivery,
        period_start: date,
        variables: dict,
        attachments: Optional[list[tuple[str, bytes, str]]] = None,
        force: bool = False,
    ) -> ReportDeliveryResult:
        template = prepared.template
        recipients = prepared.recipients
        report_type = template.name
        body = self._render_template(template, variables)
        subject = None
        if template.subject:
            subject = template.subject
            for key, value in variables.items():
                subject = subject.replace(f"{{{{{key}}}}}", str(value))

        sent = 0
        failed = 0
        skipped = 0
        errors: list[str] = []

        def _record_error(message: str) -> None:
            if message not in errors and len(errors) < 5:
                errors.append(message)

        for contact, recipient_id, recipient_type in recipients:
            if force:
                delivered = await self._dispatch(
                    template,
                    "EMAIL",
                    recipient_type,
                    recipient_id,
                    contact,
                    variables,
                    attachments=attachments,
                )
                if delivered:
                    sent += 1
                else:
                    failed += 1
                    _record_error(f"Delivery failed for {contact}")
                continue

            log_id = await asyncio.to_thread(
                self._ledger.claim,
                template_id=template.id,
                period_start=period_start,
                recipient_type=recipient_type,
                recipient_id=recipient_id,
                recipient_contact=contact,
                subject=subject,
                body=body,
            )
            if log_id is None:
                skipped += 1
                continue

            try:
                success, error = await self._email.send(contact, body, subject, attachments)
            except Exception as send_error:
                success, error = False, str(send_error)

            if success:
                await asyncio.to_thread(self._ledger.mark, log_id, "SENT", None)
                sent += 1
            else:
                error_message = error or f"Delivery failed for {contact}"
                await asyncio.to_thread(self._ledger.mark, log_id, "FAILED", error_message)
                failed += 1
                _record_error(error_message)

        if sent > 0 and failed > 0:
            outcome = "partial"
        elif sent > 0:
            outcome = "delivered"
        elif failed > 0:
            outcome = "failed"
        else:
            outcome = "nothing_to_send"

        return ReportDeliveryResult(
            report_type=report_type,
            period_start=period_start,
            outcome=outcome,
            sent=sent,
            failed=failed,
            skipped=skipped,
            errors=errors,
        )

    async def queue_to(
        self,
        report_type: str,
        emails: list[str],
        variables: dict,
        attachments: Optional[list[tuple[str, bytes, str]]] = None,
    ) -> None:
        """Queue the report to explicit addresses (manual daily send), not awaited."""
        template = await asyncio.to_thread(self._get_template_by_name, report_type)
        for email in emails:
            asyncio.create_task(
                self._dispatch(template, "EMAIL", "EMPLOYEE", 0, email, variables, attachments=attachments)
            )
