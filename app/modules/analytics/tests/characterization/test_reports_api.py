"""Characterization tests for the business report HTTP API (moved from notifications, #116).

Pins the ``/api/v1/notifications/reports/*`` routes and the internal cron triggers under
``/api/v1/notifications/internal/reports/*`` (URLs unchanged; the routes now live in analytics).

Safety: nothing here may send real email. Routes that would dispatch are exercised against a
``MagicMock`` report service and a ``MagicMock`` delivery service installed through the
dependency overrides; the tests assert what the ROUTER does with them. ``/data`` routes that
only read run against the real service.
"""

from datetime import date, timedelta
from app.shared.datetime_utils import cairo_today
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.modules.analytics.api.deps import get_business_report_service
from app.modules.notifications import ReportDeliveryResult, get_report_delivery_service

BASE = "/api/v1/notifications"


@pytest.fixture
def fake_svc(app):
    """A MagicMock standing in for the business report service (and one for the delivery
    service): nothing can be dispatched through them. Yields the report service mock."""
    svc = MagicMock()
    svc.send_weekly_report = AsyncMock()
    svc.send_monthly_report = AsyncMock()
    svc.send_daily_report = AsyncMock()
    svc.get_report_assets = MagicMock(return_value=([], {}))
    svc.get_daily_report_pdf_base64 = MagicMock(return_value=("2026-01-01", "UERG"))
    delivery = MagicMock()
    delivery.queue_to = AsyncMock()
    providers = {get_business_report_service: svc, get_report_delivery_service: delivery}
    for p, mock in providers.items():
        app.dependency_overrides[p] = (lambda m: lambda: m)(mock)
    try:
        yield svc
    finally:
        for p in providers:
            app.dependency_overrides.pop(p, None)


# ── Report triggers (router logic; dispatch stubbed) ──────────────────────────


def test_daily_report_trigger_returns_pdf(client_with_uow, override_auth, mock_admin_headers, fake_svc):
    r = client_with_uow.post(f"{BASE}/reports/daily?target_date=2026-01-01", headers=mock_admin_headers)

    assert r.status_code == 200
    assert r.json()["data"] == {"date": "2026-01-01", "pdf_base64": "UERG"}


def test_daily_report_trigger_with_recipients_queues_dispatch(
    client_with_uow, override_auth, mock_admin_headers, fake_svc
):
    r = client_with_uow.post(
        f"{BASE}/reports/daily?target_date=2026-01-01", headers=mock_admin_headers,
        json={"email_recipients": ["a@example.com", "b@example.com"]},
    )

    assert r.status_code == 200
    assert r.json()["data"] == "Daily report queued for 2 recipient(s)"


def test_daily_report_trigger_no_data_is_404(client_with_uow, override_auth, mock_admin_headers, fake_svc):
    from app.shared.exceptions import NotFoundError

    fake_svc.get_daily_report_pdf_base64.side_effect = NotFoundError("No data found for 2026-01-01")

    r = client_with_uow.post(f"{BASE}/reports/daily?target_date=2026-01-01", headers=mock_admin_headers)

    assert r.status_code == 404
    assert r.json()["error"] == "NotFoundError"
    assert r.json()["message"] == "No data found for 2026-01-01"


def test_daily_report_trigger_failure_is_500(app, override_auth, mock_admin_headers, fake_svc):
    """Fixed in #99: a failure building the PDF is a 500, not a 404 'No data found'."""
    fake_svc.get_daily_report_pdf_base64.side_effect = RuntimeError("pdf engine down")

    r = TestClient(app, raise_server_exceptions=False).post(
        f"{BASE}/reports/daily?target_date=2026-01-01", headers=mock_admin_headers
    )

    assert r.status_code == 500


def test_report_triggers_reject_future_dates(client_with_uow, override_auth, mock_admin_headers, fake_svc):
    future = (cairo_today() + timedelta(days=2)).isoformat()
    for period in ("daily", "weekly", "monthly"):
        r = client_with_uow.post(f"{BASE}/reports/{period}?target_date={future}", headers=mock_admin_headers)
        assert r.status_code == 422, period
        assert r.json()["error"] == "ValidationError"
        assert r.json()["message"] == "Report date cannot be in the future"
    for period in ("daily", "weekly", "monthly"):
        r = client_with_uow.get(f"{BASE}/reports/{period}/data?target_date={future}", headers=mock_admin_headers)
        assert r.status_code == 422, period
        assert r.json()["error"] == "ValidationError"


def test_weekly_and_monthly_triggers_force_send(client_with_uow, override_auth, mock_admin_headers, fake_svc):
    w = client_with_uow.post(f"{BASE}/reports/weekly?target_date=2026-01-07", headers=mock_admin_headers)
    m = client_with_uow.post(f"{BASE}/reports/monthly?target_date=2026-01-07", headers=mock_admin_headers)

    assert w.status_code == 200 and w.json()["data"] == "Weekly report email queued successfully."
    assert m.status_code == 200 and m.json()["data"] == "Monthly report email queued successfully."
    assert fake_svc.send_weekly_report.call_args.kwargs == {"target_date": date(2026, 1, 7), "force": True}
    assert fake_svc.send_monthly_report.call_args.kwargs == {"target_date": date(2026, 1, 7), "force": True}


def test_invalid_recipient_email_is_422(client_with_uow, override_auth, mock_admin_headers, fake_svc):
    """Fixed by the #86 handler fix (was a 500: the email validator's ValueError could not be
    JSON-serialised by the 422 handler)."""
    r = client_with_uow.post(
        f"{BASE}/reports/daily", headers=mock_admin_headers, json={"email_recipients": ["not-an-email"]}
    )
    assert r.status_code == 422
    assert r.json()["error"] == "ValidationError"


# ── GET /reports/*/data (real service, read-only) ─────────────────────────────


def test_daily_report_data_without_data_is_404(client_with_uow, override_auth, mock_admin_headers):
    """No activity on the day -> 404 NotFoundError (the only 404 left after #99)."""
    r = client_with_uow.get(f"{BASE}/reports/daily/data?target_date=2001-01-02", headers=mock_admin_headers)
    assert r.status_code == 404
    assert r.json()["error"] == "NotFoundError"
    assert r.json()["message"] == "No data found for 2001-01-02"


@pytest.mark.parametrize("period", ["weekly", "monthly"])
def test_weekly_and_monthly_data_without_data_are_zero_aggregates(client_with_uow, override_auth, mock_admin_headers, period):
    """Unchanged by #99: these endpoints have no "no data" check, so an empty period is a 200
    with zero aggregates."""
    r = client_with_uow.get(f"{BASE}/reports/{period}/data?target_date=2001-01-02", headers=mock_admin_headers)
    assert r.status_code == 200
    assert r.json()["success"] is True and isinstance(r.json()["data"], dict)


@pytest.mark.parametrize("period, method", [
    ("daily", "get_daily_report_data"),
    ("weekly", "_fetch_weekly_aggregates"),
    ("monthly", "_fetch_monthly_aggregates"),
])
def test_report_data_failure_is_500_not_404(app, override_auth, mock_admin_headers, fake_svc, period, method):
    """Fixed in #99 (every internal failure was reported as 404 'No data found'): a real
    failure now surfaces as a 500 (and is logged)."""
    getattr(fake_svc, method).side_effect = RuntimeError("database unreachable")

    r = TestClient(app, raise_server_exceptions=False).get(
        f"{BASE}/reports/{period}/data?target_date=2026-01-05", headers=mock_admin_headers
    )

    assert r.status_code == 500


# ── Internal cron triggers ────────────────────────────────────────────────────

SECRET = "char-secret-value"
TRIGGERS = ("daily", "weekly", "monthly")


def _ok_result(period="2026-01-01", outcome="delivered", **over):
    return ReportDeliveryResult(report_type="daily", period_start=date.fromisoformat(period), outcome=outcome, **over)


@pytest.mark.parametrize("name", TRIGGERS)
def test_internal_trigger_rejects_missing_wrong_and_unconfigured_secret(
    client_with_uow, fake_svc, monkeypatch, name
):
    url = f"{BASE}/internal/reports/{name}-report/trigger"
    monkeypatch.setattr(settings, "internal_trigger_secret", SECRET)
    assert client_with_uow.post(url).status_code == 401
    wrong = client_with_uow.post(url, headers={"X-Internal-Trigger-Secret": "wrong"})
    assert wrong.status_code == 401
    assert wrong.json()["message"] == "Invalid internal trigger secret"

    monkeypatch.setattr(settings, "internal_trigger_secret", "")
    empty = client_with_uow.post(url, headers={"X-Internal-Trigger-Secret": ""})
    assert empty.status_code == 401
    assert empty.json()["message"] == "Internal trigger secret not configured"
    getattr(fake_svc, f"send_{name}_report").assert_not_called()


@pytest.mark.parametrize("name", TRIGGERS)
def test_internal_trigger_success_envelope(client_with_uow, fake_svc, monkeypatch, name):
    monkeypatch.setattr(settings, "internal_trigger_secret", SECRET)
    getattr(fake_svc, f"send_{name}_report").return_value = _ok_result(sent=2)

    r = client_with_uow.post(
        f"{BASE}/internal/reports/{name}-report/trigger?target_date=2026-01-01",
        headers={"X-Internal-Trigger-Secret": SECRET},
    )

    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"success", "data", "message"}
    assert body["success"] is True
    assert body["message"] == "daily delivered for 2026-01-01 (2 sent, 0 failed, 0 skipped)"
    assert body["data"]["outcome"] == "delivered" and body["data"]["sent"] == 2
    assert getattr(fake_svc, f"send_{name}_report").call_args.kwargs == {
        "target_date": date(2026, 1, 1), "force": False,
    }


def test_internal_trigger_failure_outcomes_are_500(client_with_uow, fake_svc, monkeypatch):
    monkeypatch.setattr(settings, "internal_trigger_secret", SECRET)
    fake_svc.send_daily_report.return_value = _ok_result(outcome="failed", failed=1, errors=["smtp down"])

    r = client_with_uow.post(
        f"{BASE}/internal/reports/daily-report/trigger?target_date=2026-01-01",
        headers={"X-Internal-Trigger-Secret": SECRET},
    )

    assert r.status_code == 500
    body = r.json()
    assert body["success"] is False
    assert body["error"] == "ScheduledReportDeliveryError"
    assert body["message"] == "daily delivery failed for 2026-01-01 (0 sent, 1 failed, 0 skipped)"


def test_internal_trigger_defaults_to_yesterday(client_with_uow, fake_svc, monkeypatch):
    monkeypatch.setattr(settings, "internal_trigger_secret", SECRET)
    fake_svc.send_daily_report.return_value = _ok_result(outcome="nothing_to_send")

    r = client_with_uow.post(
        f"{BASE}/internal/reports/daily-report/trigger", headers={"X-Internal-Trigger-Secret": SECRET}
    )

    assert r.status_code == 200
    passed = fake_svc.send_daily_report.call_args.kwargs["target_date"]
    assert isinstance(passed, date) and passed < cairo_today() + timedelta(days=1)
