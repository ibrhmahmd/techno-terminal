"""Tests for the SQL report delivery ledger."""
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlmodel import delete, select

from app.db.connection import get_session
from app.modules.notifications.models.notification_log import NotificationLog
from app.modules.notifications.models.notification_template import NotificationTemplate
from app.modules.notifications.repositories.report_delivery_ledger import (
    SqlReportDeliveryLedger,
)


@pytest.fixture
def ledger_case(db_session):
    tag = uuid4().hex
    contact = f"ledger-{tag}@example.com"
    template = NotificationTemplate(
        name=f"ledger_test_{tag}",
        channel="EMAIL",
        subject="Ledger test",
        body="<p>Ledger test</p>",
        variables=[],
        is_standard=False,
        is_active=False,
    )
    db_session.add(template)
    db_session.commit()
    template_id = template.id

    try:
        yield {
            "template_id": template_id,
            "recipient_contact": contact,
            "period_start": date(2026, 9, 25),
        }
    finally:
        with get_session() as session:
            session.exec(
                delete(NotificationLog).where(
                    NotificationLog.recipient_contact == contact
                )
            )
            session.exec(
                delete(NotificationTemplate).where(
                    NotificationTemplate.id == template_id
                )
            )
            session.commit()


def _claim(ledger: SqlReportDeliveryLedger, case: dict, body: str = "Ledger body"):
    return ledger.claim(
        template_id=case["template_id"],
        period_start=case["period_start"],
        recipient_type="ADDITIONAL",
        recipient_id=424242,
        recipient_contact=case["recipient_contact"],
        subject="Ledger test",
        body=body,
    )


class TestSqlReportDeliveryLedger:
    def test_duplicate_claim_returns_none(self, ledger_case):
        ledger = SqlReportDeliveryLedger()

        first = _claim(ledger, ledger_case)
        duplicate = _claim(ledger, ledger_case)

        assert isinstance(first, int)
        assert duplicate is None

    def test_claim_succeeds_after_previous_claim_is_marked_failed(
        self, ledger_case
    ):
        ledger = SqlReportDeliveryLedger()
        first = _claim(ledger, ledger_case)

        assert isinstance(first, int)
        ledger.mark(first, "FAILED", "smtp unavailable")
        retry = _claim(ledger, ledger_case)

        assert isinstance(retry, int)
        assert retry != first

    def test_stale_pending_claim_is_taken_over(self, db_session, ledger_case):
        ledger = SqlReportDeliveryLedger()
        stale = NotificationLog(
            template_id=ledger_case["template_id"],
            channel="EMAIL",
            recipient_type="ADDITIONAL",
            recipient_id=424242,
            recipient_contact=ledger_case["recipient_contact"],
            subject="Ledger test",
            body="Stale body",
            status="PENDING",
            report_period_start=ledger_case["period_start"],
            created_at=datetime.now(timezone.utc) - timedelta(minutes=16),
        )
        db_session.add(stale)
        db_session.commit()
        stale_id = stale.id

        claim_id = _claim(ledger, ledger_case)

        assert isinstance(claim_id, int)
        assert claim_id != stale_id
        with get_session() as session:
            rows = list(
                session.exec(
                    select(NotificationLog).where(
                        NotificationLog.recipient_contact
                        == ledger_case["recipient_contact"]
                    )
                ).all()
            )
        rows_by_id = {row.id: row for row in rows}
        assert rows_by_id[stale_id].status == "FAILED"
        assert rows_by_id[stale_id].error_message == "abandoned claim (stale PENDING)"
        assert rows_by_id[claim_id].status == "PENDING"
        assert rows_by_id[claim_id].report_period_start == ledger_case["period_start"]
