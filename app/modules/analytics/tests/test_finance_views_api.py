"""API tests for the v_finance_* view endpoints (#115 PR A)."""

import pytest

from app.api.deps import get_current_user
from app.modules.auth.models.auth_models import User
from app.shared.datetime_utils import cairo_today
from app.testing.db_helpers import (
    create_minimal_group_bundle,
    create_student_with_enrollment,
    create_test_payment,
    create_test_receipt,
)

BASE = "/api/v1/analytics/finance"

EXPECTED_KEYS = {
    "outstanding-balances": {
        "student_id", "student_name", "phone", "enrollment_id", "group_name", "course_name",
        "level_number", "enrollment_status", "amount_due", "discount_applied", "net_due",
        "total_paid", "balance_owed", "enrolled_at", "days_since_enrollment",
    },
    "monthly-revenue": {
        "month", "receipt_count", "payment_line_count", "gross_collected", "total_refunded",
        "total_charged", "net_revenue",
    },
    "revenue-by-course": {
        "course_id", "course_name", "enrollment_count", "total_billed", "total_discounts",
        "net_billed", "net_collected", "outstanding", "collection_rate_pct",
    },
    "collection-rate-by-group": {
        "group_id", "group_name", "course_name", "group_status", "active_enrollments",
        "total_net_due", "total_collected", "total_outstanding", "collection_rate_pct",
    },
    "payment-method-breakdown": {"month", "payment_method", "receipt_count", "amount_collected"},
    "contract-instructor-costs": {
        "group_level_id", "course_name", "group_name", "level_number", "level_status",
        "effective_from", "effective_to", "instructor_name", "contract_percentage",
        "revenue_collected", "instructor_cost", "net_after_instructor",
    },
    "part-time-group-allocation": {
        "employee_id", "instructor_name", "monthly_salary", "group_id", "group_name",
        "course_name", "level_number", "level_status", "sessions_planned", "effective_from",
        "effective_to", "enrolled_students", "round_revenue",
    },
    "total-payroll-vs-revenue": {
        "month", "net_revenue", "contract_instructor_cost", "fixed_staff_cost",
        "total_known_cost", "estimated_profit",
    },
    "discount-impact": {
        "month", "course_name", "total_enrollments", "discounted_enrollments", "gross_billed",
        "total_discount_given", "discount_rate_pct", "net_after_discount",
    },
    "high-risk-balances": {
        "student_id", "student_name", "phone", "enrollment_id", "group_name", "course_name",
        "level_number", "enrolled_at", "days_overdue", "amount_due", "discount_applied",
        "net_due", "total_paid", "balance_owed", "aging_bucket",
    },
    "group-revenue-summary": {
        "group_id", "group_name", "course_name", "group_status", "total_enrollments",
        "active_enrollments", "dropped_enrollments", "transferred_enrollments", "gross_billed",
        "discounts_given", "net_billed", "net_collected", "outstanding",
    },
    "waiting-list-revenue-potential": {
        "course_id", "course_name", "waiting_students", "avg_enrollment_fee",
        "potential_revenue_egp",
    },
}
SUMMARY_KEYS = {
    "revenue_this_month", "total_net_revenue", "ar_enrollment_count", "ar_total_owed",
    "high_risk_count", "high_risk_total_owed", "discounts_this_month",
    "active_contract_payroll", "waiting_list_potential",
}


@pytest.fixture
def seeded(uow):
    """One student, enrollment (500 due) and a 200 payment, inside the rollback-only uow."""
    s = uow.session
    course, group, _level, _ = create_minimal_group_bundle(s)
    _parent, student, enrollment = create_student_with_enrollment(s, group.id, amount_due=500)
    receipt = create_test_receipt(s)
    create_test_payment(s, receipt.id, student.id, 200, enrollment_id=enrollment.id)
    return student, group, course


def test_summary(client_with_uow, override_auth):
    r = client_with_uow.get(f"{BASE}/summary")
    assert r.status_code == 200
    body = r.json()
    assert body["success"] is True
    assert set(body["data"]) == SUMMARY_KEYS


@pytest.mark.parametrize("path", sorted(EXPECTED_KEYS))
def test_list_endpoints_shape(client_with_uow, override_auth, seeded, path):
    r = client_with_uow.get(f"{BASE}/{path}")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["success"] is True
    assert isinstance(body["data"], list)
    for item in body["data"]:
        assert set(item) == EXPECTED_KEYS[path]


def test_outstanding_balances_seeded_value(client_with_uow, override_auth, seeded):
    student, _group, _course = seeded
    rows = client_with_uow.get(f"{BASE}/outstanding-balances").json()["data"]
    row = next(r for r in rows if r["student_id"] == student.id)
    assert row["net_due"] == 500
    assert row["total_paid"] == 200
    assert row["balance_owed"] == 300


def test_group_revenue_summary_seeded_value(client_with_uow, override_auth, seeded):
    _student, group, _course = seeded
    rows = client_with_uow.get(f"{BASE}/group-revenue-summary").json()["data"]
    row = next(r for r in rows if r["group_id"] == group.id)
    assert row["net_collected"] == 200


def test_monthly_revenue_includes_payment(client_with_uow, override_auth, seeded):
    rows = client_with_uow.get(f"{BASE}/monthly-revenue").json()["data"]
    assert any(r["net_revenue"] and r["net_revenue"] >= 200 for r in rows)


def test_requires_auth(client):
    assert client.get(f"{BASE}/summary").status_code == 401


def test_non_admin_forbidden(app, client_with_uow):
    instructor = User(id=999999, username="x", role="instructor", supabase_uid="x", is_active=True)

    async def _instructor():
        return instructor

    app.dependency_overrides[get_current_user] = _instructor
    try:
        for path in ["summary", *EXPECTED_KEYS]:
            assert client_with_uow.get(f"{BASE}/{path}").status_code == 403, path
    finally:
        app.dependency_overrides.pop(get_current_user, None)
