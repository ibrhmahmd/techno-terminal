"""API tests for the v_bi_* view endpoints (#115 PR B)."""

import pytest

from app.api.deps import get_current_user
from app.modules.auth.models.auth_models import User
from app.testing.db_helpers import (
    create_minimal_group_bundle,
    create_student_with_enrollment,
    create_test_payment,
    create_test_receipt,
)

BASE = "/api/v1/analytics/bi"

# Views that always return exactly one row: data is an object, not a list.
SINGLE = {"avg-revenue-per-student", "billed-vs-collected", "current-wait-duration", "demographics-completeness", "kpi-header", "waiting-conversion-stats", "waiting-list-summary"}

EXPECTED_KEYS = {
    "attendance-rate": {"status", "records", "pct"},
    "avg-revenue-per-student": {"paying_students", "total_revenue", "avg_revenue_per_student"},
    "billed-vs-collected": {"total_billed_gross", "total_discounts", "total_billed_net", "enrollment_count", "unique_students", "total_collected", "collection_rate_pct"},
    "contract-instructor-cost": {"employee_id", "full_name", "revenue_share_pct", "active_groups", "active_enrollments", "total_level_value", "estimated_cost"},
    "contract-instructors-idle": {"employee_id", "full_name", "employment_type"},
    "course-performance": {"course_id", "course", "category", "price_per_level", "groups", "students", "revenue", "total_billed", "collection_rate_pct"},
    "current-wait-duration": {"avg_days_waiting", "longest_wait_days", "shortest_wait_days", "median_wait_days", "waiting_students"},
    "demographics-completeness": {"missing_demographics", "missing_gender", "missing_dob", "total_students", "completeness_pct"},
    "enrollment-status": {"status", "enrollments", "pct"},
    "founding-cohort-status": {"status", "student_count"},
    "gender-age-breakdown": {"gender", "student_count", "avg_age", "min_age", "max_age"},
    "groups-over-capacity": {"group_id", "group_name", "course_name", "max_capacity", "enrolled", "over_by"},
    "headcount-by-type": {"employment_type", "headcount", "total_monthly_salary"},
    "instructor-load": {"employee_id", "full_name", "employment_type", "active_groups", "active_students"},
    "kpi-header": {"active_students", "waiting_students", "new_students_this_month", "revenue_this_month", "revenue_all_time", "collection_rate_pct", "avg_revenue_per_student", "active_groups", "total_courses", "groups_over_capacity", "idle_contract_instructors", "demographics_completeness_pct"},
    "monthly-revenue": {"month", "month_date", "num_payments", "revenue"},
    "new-students-monthly": {"month", "month_date", "new_students"},
    "payment-completeness": {"payment_state", "enrollments", "billed", "collected", "pct_of_enrollments"},
    "payment-method-mix": {"payment_method", "receipt_count", "total_collected", "pct_of_total"},
    "waiting-conversion-stats": {"total_conversions", "avg_days_to_convert", "min_days", "max_days", "median_days"},
    "waiting-list-by-month": {"joined_month", "joined_month_date", "waiting_students"},
    "waiting-list-summary": {"waiting_total", "waiting_with_enrollment", "waiting_never_enrolled"},
    "weekly-schedule": {"day", "afternoon_groups", "evening_groups", "total_groups", "students_enrolled"},
}


@pytest.fixture
def seeded(uow):
    """One student, enrollment (500 due) and a 200 payment, inside the rollback-only uow."""
    s = uow.session
    _course, group, _level, _ = create_minimal_group_bundle(s)
    _parent, student, enrollment = create_student_with_enrollment(s, group.id, amount_due=500)
    receipt = create_test_receipt(s)
    create_test_payment(s, receipt.id, student.id, 200, enrollment_id=enrollment.id)
    return student, group


@pytest.mark.parametrize("path", sorted(EXPECTED_KEYS))
def test_endpoint_shape(client_with_uow, override_auth, seeded, path):
    r = client_with_uow.get(f"{BASE}/{path}")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["success"] is True
    if path in SINGLE:
        assert set(body["data"]) == EXPECTED_KEYS[path]
    else:
        assert isinstance(body["data"], list)
        for item in body["data"]:
            assert set(item) == EXPECTED_KEYS[path]


def test_enrollment_status_counts_seeded(client_with_uow, override_auth, seeded):
    rows = client_with_uow.get(f"{BASE}/enrollment-status").json()["data"]
    assert next(r for r in rows if r["status"] == "active")["enrollments"] >= 1


def test_monthly_revenue_includes_payment(client_with_uow, override_auth, seeded):
    rows = client_with_uow.get(f"{BASE}/monthly-revenue").json()["data"]
    assert any(r["revenue"] and r["revenue"] >= 200 for r in rows)


def test_payment_method_mix_includes_payment(client_with_uow, override_auth, seeded):
    rows = client_with_uow.get(f"{BASE}/payment-method-mix").json()["data"]
    assert sum(r["total_collected"] for r in rows) >= 200


def test_kpi_header_counts_seeded_revenue(client_with_uow, override_auth, seeded):
    data = client_with_uow.get(f"{BASE}/kpi-header").json()["data"]
    assert data["revenue_all_time"] >= 200


@pytest.mark.parametrize("path", sorted(EXPECTED_KEYS))
def test_requires_auth(client, path):
    assert client.get(f"{BASE}/{path}").status_code == 401


def test_non_admin_forbidden(app, client_with_uow):
    instructor = User(id=999999, username="x", role="instructor", supabase_uid="x", is_active=True)

    async def _instructor():
        return instructor

    app.dependency_overrides[get_current_user] = _instructor
    try:
        for path in EXPECTED_KEYS:
            assert client_with_uow.get(f"{BASE}/{path}").status_code == 403, path
    finally:
        app.dependency_overrides.pop(get_current_user, None)
