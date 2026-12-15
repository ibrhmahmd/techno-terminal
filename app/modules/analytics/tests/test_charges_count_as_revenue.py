"""#115 (migration 094): a `charge` transaction counts as revenue in the revenue views.

Seeds payment 300 + charge 50 + refund 20 on one enrollment and checks, as deltas (other rows in the
DB do not matter), that the charge shows up in the finance endpoints and the BI views.
"""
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


def _rows(client, headers, path):
    r = client.get(f"{BASE}/{path}", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["data"]


def _month_row(rows, **match):
    month = cairo_today().replace(day=1).isoformat()
    row = next((r for r in rows if r["month"] == month and all(r.get(k) == v for k, v in match.items())), None)
    return row


def _num(row, key):
    return float(row[key]) if row else 0.0


def _sql(s, query, **params):
    return s.execute(text(query), params).mappings().all()


def _bi_snapshot(s):
    month = cairo_today().replace(day=1)
    monthly = _sql(s, "SELECT revenue, num_payments FROM v_bi_monthly_revenue WHERE month_date = :m", m=month)
    return {
        "monthly_revenue": float(monthly[0]["revenue"]) if monthly else 0.0,
        "num_payments": monthly[0]["num_payments"] if monthly else 0,
        "collected": float(_sql(s, "SELECT total_collected FROM v_bi_billed_vs_collected")[0]["total_collected"]),
        "kpi_all_time": float(_sql(s, "SELECT revenue_all_time FROM v_bi_kpi_header")[0]["revenue_all_time"]),
        "completeness": float(_sql(s, "SELECT COALESCE(sum(collected), 0) AS c FROM v_bi_payment_completeness")[0]["c"]),
    }


def _seed(s):
    course, group, _level, _ = create_minimal_group_bundle(s, session_count=1)
    _, student, enr = create_student_with_enrollment(s, group.id, amount_due=500)
    receipt = create_test_receipt(s, payment_method="cash")
    for amount, ttype in ((300, "payment"), (50, "charge"), (20, "refund")):
        create_test_payment(s, receipt.id, student.id, amount, enrollment_id=enr.id, transaction_type=ttype)
    s.commit()
    return course, group


def test_charge_counts_as_revenue(client_with_uow, override_auth, mock_admin_headers, uow):
    s, c, h = uow.session, client_with_uow, mock_admin_headers
    monthly0 = _month_row(_rows(c, h, "monthly-revenue"))
    method0 = _month_row(_rows(c, h, "payment-method-breakdown"), payment_method="cash")
    bi0 = _bi_snapshot(s)

    course, group = _seed(s)

    monthly = _month_row(_rows(c, h, "monthly-revenue"))
    assert _num(monthly, "gross_collected") - _num(monthly0, "gross_collected") == pytest.approx(300)
    assert _num(monthly, "total_charged") - _num(monthly0, "total_charged") == pytest.approx(50)
    assert _num(monthly, "net_revenue") - _num(monthly0, "net_revenue") == pytest.approx(330)

    method = _month_row(_rows(c, h, "payment-method-breakdown"), payment_method="cash")
    assert _num(method, "amount_collected") - _num(method0, "amount_collected") == pytest.approx(350)

    by_course = next(r for r in _rows(c, h, "revenue-by-course") if r["course_id"] == course.id)
    assert float(by_course["net_collected"]) == pytest.approx(330)
    assert float(by_course["outstanding"]) == pytest.approx(float(by_course["net_billed"]) - 330)

    by_group = next(r for r in _rows(c, h, "group-revenue-summary") if r["group_id"] == group.id)
    assert float(by_group["net_collected"]) == pytest.approx(330)

    bi = _bi_snapshot(s)
    assert bi["monthly_revenue"] - bi0["monthly_revenue"] == pytest.approx(350)  # BI revenue is not net of refunds
    assert bi["num_payments"] - bi0["num_payments"] == 1  # the count stays payment-only
    assert bi["collected"] - bi0["collected"] == pytest.approx(350)
    assert bi["kpi_all_time"] - bi0["kpi_all_time"] == pytest.approx(350)
    assert bi["completeness"] - bi0["completeness"] == pytest.approx(350)
    perf = _sql(s, "SELECT revenue FROM v_bi_course_performance WHERE course_id = :c", c=course.id)[0]
    assert float(perf["revenue"]) == pytest.approx(350)
