"""#332: POST /notifications/logs/{id}/retry re-sends a FAILED email log and records the attempt."""
from datetime import date
from unittest.mock import MagicMock

import pytest
from sqlmodel import select

from app.core.config import settings
from app.db.uow import unit_of_work
from app.modules.notifications.dispatchers import email_dispatcher
from app.modules.notifications.dispatchers.email_dispatcher import GmailEmailDispatcher
from app.modules.notifications.models.notification_log import NotificationLog

URL = "/api/v1/notifications/logs/{}/retry"


@pytest.fixture
def make_log():
    ids = []

    def _make(**kw):
        fields = dict(
            channel="EMAIL", recipient_type="PARENT", recipient_id=1,
            recipient_contact="parent@example.com", subject="Hi", body="<p>x</p>", status="FAILED",
            error_message="boom", retry_count=0,
        )
        with unit_of_work() as uow:
            log = NotificationLog(**{**fields, **kw})
            uow.session.add(log)
            uow.commit()
            ids.append(log.id)
            return log.id

    yield _make
    with unit_of_work() as uow:
        for log in uow.session.exec(select(NotificationLog).where(NotificationLog.id.in_(ids))):
            uow.session.delete(log)
        uow.commit()


def _row(log_id):
    with unit_of_work(keep_loaded=True) as uow:
        return uow.session.get(NotificationLog, log_id)


def test_retry_success(client, override_auth, mock_admin_headers, make_log, dispatch_recorder):
    log_id = make_log()
    r = client.post(URL.format(log_id), headers=mock_admin_headers)
    assert r.status_code == 200
    assert r.json()["data"]["status"] == "SENT"
    row = _row(log_id)
    assert (row.status, row.retry_count, row.error_message) == ("SENT", 1, None)
    assert row.sent_at is not None
    sent = dispatch_recorder.sent_emails[-1]
    assert (sent.body, sent.subject) == ("<p>x</p>", "Hi")


def test_retry_dispatch_failure(client, override_auth, mock_admin_headers, make_log, monkeypatch):
    async def fail(self, *a, **kw):
        return False, "smtp down"

    monkeypatch.setattr(GmailEmailDispatcher, "send", fail)
    log_id = make_log(retry_count=2)
    r = client.post(URL.format(log_id), headers=mock_admin_headers)
    assert r.status_code == 200
    row = _row(log_id)
    assert (row.status, row.retry_count, row.error_message) == ("FAILED", 3, "smtp down")


def test_retry_unknown_id_is_404(client, override_auth, mock_admin_headers):
    assert client.post(URL.format(2_000_000_000), headers=mock_admin_headers).status_code == 404


@pytest.mark.parametrize(
    "kw", [{"status": "SENT"}, {"status": "PENDING"}, {"channel": "WHATSAPP"}, {"report_period_start": date(2026, 1, 1)}]
)
def test_retry_refused_is_409(client, override_auth, mock_admin_headers, make_log, kw):
    log_id = make_log(**kw)
    assert client.post(URL.format(log_id), headers=mock_admin_headers).status_code == 409
    assert _row(log_id).retry_count == 0


def test_retry_requires_auth(client):
    assert client.post(URL.format(1)).status_code in (401, 403)


@pytest.mark.real_dispatchers
def test_retry_respects_allowlist(client, override_auth, mock_admin_headers, make_log, monkeypatch):
    smtp = MagicMock()
    monkeypatch.setattr(email_dispatcher.smtplib, "SMTP_SSL", smtp)
    monkeypatch.setattr(settings, "notification_allowlist", "owner@example.com")
    log_id = make_log(recipient_contact="stranger@example.com")
    r = client.post(URL.format(log_id), headers=mock_admin_headers)
    assert r.status_code == 200
    row = _row(log_id)
    assert row.status == "FAILED" and row.error_message.startswith("suppressed")
    smtp.assert_not_called()
