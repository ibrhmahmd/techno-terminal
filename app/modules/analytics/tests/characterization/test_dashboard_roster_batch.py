"""Pins GET /dashboard/daily-overview rosters and proves the query count is flat in the group count (#293)."""
from datetime import date, timedelta

from app.testing.db_helpers import (
    create_minimal_group_bundle,
    create_student_with_enrollment,
    create_test_attendance,
    create_test_payment,
    create_test_receipt,
)
from app.shared.datetime_utils import utc_now
from app.testing.query_counter import count_queries

URL = "/api/v1/dashboard/daily-overview?date="


def _seed(uow, n_groups: int, day: date):
    """n_groups groups with a session on `day`; the first also has paid/dropped/deleted students."""
    s = uow.session
    out = []
    for i in range(n_groups):
        _, group, level, sessions = create_minimal_group_bundle(s, session_count=2)
        sessions[0].session_date = day
        s.add(sessions[0])
        s.commit()
        _, st_a, en_a = create_student_with_enrollment(s, group.id, student_name=f"B {i} {group.id}", amount_due=500)
        _, st_b, en_b = create_student_with_enrollment(s, group.id, student_name=f"A {i} {group.id}", amount_due=300)
        receipt = create_test_receipt(s)
        create_test_payment(s, receipt.id, st_a.id, 200, enrollment_id=en_a.id)
        create_test_payment(s, receipt.id, st_b.id, 300, enrollment_id=en_b.id)
        create_test_attendance(s, st_a.id, sessions[0].id, en_a.id)
        out.append((group, st_a, st_b, en_a, en_b))
    group = out[0][0]
    # a soft-deleted student and a dropped enrollment must stay out of the roster
    _, st_del, _ = create_student_with_enrollment(s, group.id, amount_due=100)
    st_del.deleted_at = utc_now()
    s.add(st_del)
    _, _, en_drop = create_student_with_enrollment(s, group.id, amount_due=100)
    en_drop.status = "dropped"
    s.add(en_drop)
    s.commit()
    # a group with no enrollments at all
    _, empty, _, es = create_minimal_group_bundle(s, session_count=1)
    es[0].session_date = day
    s.add(es[0])
    s.commit()
    return out, empty


def _get(client, headers, day):
    r = client.get(URL + day.isoformat(), headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["data"]


def test_rosters_pinned(client_with_uow, override_auth, mock_admin_headers, uow):
    day = date(2031, 3, 3)
    groups, empty = _seed(uow, 3, day)
    data = _get(client_with_uow, mock_admin_headers, day)
    by_group = {g["group_id"]: g["roster"] for g in data["scheduled_groups"]}
    for group, st_a, st_b, *_ in groups:
        assert by_group[group.id] == [
            {"student_id": st_b.id, "student_name": st_b.full_name, "gender": "male",
             "billing_status": "paid", "balance": 0.0},
            {"student_id": st_a.id, "student_name": st_a.full_name, "gender": "male",
             "billing_status": "due", "balance": 300.0},
        ]
    assert by_group[empty.id] == []


def test_query_count_flat_in_group_count(client_with_uow, override_auth, mock_admin_headers, uow):
    def run(n, day):
        _seed(uow, n, day)
        with count_queries() as q:
            _get(client_with_uow, mock_admin_headers, day)
        return len(q)

    small = run(2, date(2032, 4, 4))
    large = run(6, date(2032, 5, 5))
    assert large == small, (small, large)
