"""#115: the daily revenue endpoints read v_finance_daily_revenue.

Pins: net = payment + charge - refund, soft-deleted payments excluded, and a receipt whose only
payment is soft-deleted is not counted.
"""
from datetime import datetime, timezone

import pytest
from sqlalchemy import text

from app.shared.datetime_utils import cairo_today
from app.testing.db_helpers import (
    create_minimal_group_bundle,
    create_student_with_enrollment,
    create_test_payment,
    create_test_receipt,
)

BASE = "/api/v1/analytics/finance"


def _seed(s, day):
    """cash: payment 300 + charge 50 + deleted 1000; card: refund 20; transfer: only a deleted 500."""
    _, group, _, _ = create_minimal_group_bundle(s, session_count=1)
    _, student, enr = create_student_with_enrollment(s, group.id, amount_due=500)
    paid_at = datetime(day.year, day.month, day.day, 10, 0, tzinfo=timezone.utc)  # noon in Cairo

    def pay(method, amount, ttype="payment", receipt=None):
        r = receipt or create_test_receipt(s, payment_method=method, paid_at=paid_at)
        return r, create_test_payment(
            s, r.id, student.id, amount, enrollment_id=enr.id, transaction_type=ttype
        )

    cash, _p = pay("cash", 300)
    pay("cash", 50, "charge", cash)
    _, deleted = pay("cash", 1000, receipt=cash)
    pay("card", 20, "refund")
    _, only_deleted = pay("transfer", 500)
    for p in (deleted, only_deleted):
        s.execute(text("UPDATE payments SET deleted_at = now() WHERE id = :i"), {"i": p.id})
    s.commit()


def _get(client, headers, path, **params):
    r = client.get(f"{BASE}/{path}", params=params, headers=headers)
    assert r.status_code == 200
    return r.json()["data"]


def test_revenue_by_date_and_method_pin_the_rules(client_with_uow, override_auth, mock_admin_headers, uow):
    day = datetime(2001, 2, 3).date()
    _seed(uow.session, day)
    rng = {"start": day.isoformat(), "end": day.isoformat()}

    by_date = _get(client_with_uow, mock_admin_headers, "revenue-by-date", **rng)
    assert [(d["day"], float(d["net_revenue"])) for d in by_date] == [("2001-02-03", 330.0)]

    by_method = {m["payment_method"]: m for m in _get(client_with_uow, mock_admin_headers, "revenue-by-method", **rng)}
    assert set(by_method) == {"cash", "card"}  # transfer: its only payment is soft-deleted
    assert float(by_method["cash"]["net_revenue"]) == 350.0
    assert by_method["cash"]["receipt_count"] == 1
    assert float(by_method["card"]["net_revenue"]) == -20.0
    assert by_method["card"]["receipt_count"] == 1


def test_revenue_metrics_counts_the_seeded_day(client_with_uow, override_auth, mock_admin_headers, uow):
    before = _get(client_with_uow, mock_admin_headers, "revenue-metrics", months=1)
    _seed(uow.session, cairo_today())
    after = _get(client_with_uow, mock_admin_headers, "revenue-metrics", months=1)

    assert after["total_revenue"] - before["total_revenue"] == pytest.approx(330.0)
    assert after["total_receipts"] - before["total_receipts"] == 2  # cash + card, not the deleted-only one
