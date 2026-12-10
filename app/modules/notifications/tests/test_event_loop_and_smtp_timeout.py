"""#248: blocking work stays off the event loop; SMTP sends cannot hang."""
import asyncio
import smtplib
import socket
from datetime import date
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest

from app.modules.finance import CreateReceiptServiceDTO, ReceiptLineInput, ReceiptService
from app.db.uow import unit_of_work
from app.modules.finance.tests.characterization.test_finance_api import _seed_enrollment
from app.modules.finance.tests.fakes import FakePaymentNotifier
from app.modules.notifications.dispatchers.email_dispatcher import GmailEmailDispatcher
from app.modules.notifications.repositories.notification_repository import NotificationRepository
from app.modules.notifications.services.payment_notifications import PaymentNotificationService
from app.modules.notifications.tests.test_internal_scheduler import _build_report_service
from app.testing.notification_mocks import InMemoryReportDeliveryLedger, MockEmailDispatcher


@pytest.fixture
def threaded(monkeypatch):
    """Spy on asyncio.to_thread: records the callables, still runs them."""
    calls = []
    real = asyncio.to_thread

    async def spy(func, /, *args, **kwargs):
        calls.append(getattr(func, "__name__", None) or getattr(func, "_mock_name", None))
        return await real(func, *args, **kwargs)

    monkeypatch.setattr(asyncio, "to_thread", spy)
    return calls


@pytest.mark.real_dispatchers
@pytest.mark.anyio
async def test_smtp_connects_with_timeout(monkeypatch):
    smtp = MagicMock()
    ssl = Mock(return_value=smtp)
    monkeypatch.setattr(smtplib, "SMTP_SSL", ssl)
    monkeypatch.setenv("NOTIFICATION_ALLOWLIST", "*")

    await GmailEmailDispatcher().send("a@example.com", "<p>x</p>", "s")

    assert ssl.call_args.kwargs["timeout"] == 30


@pytest.mark.real_dispatchers
@pytest.mark.anyio
async def test_smtp_timeout_is_a_failed_send(monkeypatch):
    monkeypatch.setattr(smtplib, "SMTP_SSL", Mock(side_effect=socket.timeout("timed out")))

    ok, error = await GmailEmailDispatcher().send("a@example.com", "<p>x</p>", "s")

    assert ok is False
    assert "timeout" in error.lower()


@pytest.mark.anyio
async def test_report_trigger_blocking_work_runs_in_threads(threaded):
    report_date = date(2026, 9, 25)
    service = _build_report_service(InMemoryReportDeliveryLedger(), MockEmailDispatcher(), report_date)

    result = await service.send_daily_report(report_date)

    assert result.outcome == "delivered"
    assert "_prepare_daily_report" in threaded
    assert threaded.count("claim") == 2 and threaded.count("mark") == 2


def test_receipt_pdf_is_built_in_a_thread_after_the_session_closes(db_session, monkeypatch):
    _, _, student, enrollment = _seed_enrollment(db_session)
    with unit_of_work() as uow:
        receipt = ReceiptService(uow, notifier=FakePaymentNotifier()).create(
            CreateReceiptServiceDTO(
                lines=[ReceiptLineInput(student_id=student.id, enrollment_id=enrollment.id, amount=100.0)],
                payer_name="Parent",
                payment_method="cash",
                received_by_user_id=None,
                allow_credit=True,
            )
        )
    calls: list[str] = []
    real = asyncio.to_thread

    async def spy(func, /, *args, **kwargs):
        calls.append(func.__name__)
        return await real(func, *args, **kwargs)

    monkeypatch.setattr(asyncio, "to_thread", spy)
    pdf = Mock(return_value=b"%PDF stub")
    pdf.__name__ = "build_receipt_pdf"
    monkeypatch.setattr(
        "app.modules.notifications.services.payment_notifications.build_receipt_pdf", pdf
    )
    service = PaymentNotificationService(NotificationRepository(db_session))
    template = MagicMock(is_active=True)
    service._get_template_by_name = Mock(return_value=template)
    service._resolve_notification_recipients = Mock(return_value=[("a@example.com", 1, "EMPLOYEE")])
    service._dispatch = AsyncMock(return_value=True)

    asyncio.run(service._process_received(receipt.receipt_id, student.id, "100.0", "R-1"))

    assert calls == ["_load_receipt_context", "build_receipt_pdf"]
    pdf.assert_called_once()
    attachments = service._dispatch.call_args.kwargs["attachments"]
    assert attachments[0][1] == b"%PDF stub"


@pytest.mark.anyio
async def test_handler_and_dispatch_db_work_runs_off_the_loop(monkeypatch):
    """#320: a handler's reads and _dispatch's log writes run in threads, not on the loop."""
    import threading
    from app.modules.notifications.services.competition_notifications import CompetitionNotificationService
    from app.modules.notifications.services.base_notification_service import BaseNotificationService

    loop_thread = threading.get_ident()
    seen: list[int] = []
    template = Mock(is_active=True, subject="s", body="b", id=1)

    def record(*_a, **_k):
        seen.append(threading.get_ident())
        return template

    monkeypatch.setattr(BaseNotificationService, "_get_template_by_name", record)
    monkeypatch.setattr(BaseNotificationService, "_resolve_notification_recipients",
                        lambda *a, **k: [("owner@example.com", 1, "EMPLOYEE")])
    monkeypatch.setattr(BaseNotificationService, "_get_student_name", record)
    monkeypatch.setattr(BaseNotificationService, "_create_log", record)
    monkeypatch.setattr(BaseNotificationService, "_update_log", record)
    service = CompetitionNotificationService(Mock())
    service._email = MockEmailDispatcher()

    await service._process_placement(1, 2, "Team", "Comp", 1, None)

    assert len(seen) == 4  # template, student name, create log, update log
    assert loop_thread not in seen
