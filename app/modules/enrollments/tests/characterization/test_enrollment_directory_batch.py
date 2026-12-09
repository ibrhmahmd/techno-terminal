"""Pins the enrollment directory reads and proves their query count is flat in the enrollment count (#293)."""
from app.shared.datetime_utils import utc_now
from app.testing.db_helpers import (
    create_student_with_enrollment,
    create_test_attendance,
    create_test_course,
    create_test_enrollment,
    create_test_group,
    create_test_group_level,
    create_test_payment,
    create_test_receipt,
    create_test_session,
)
from app.testing.query_counter import count_queries


def _enroll(s, group, session_row, n, *, paid=0.0, attended=0, amount_due=500, level=1):
    _, student, enr = create_student_with_enrollment(
        s, group.id, level_number=level, student_name=f"S{n:02d} {group.id}", amount_due=amount_due
    )
    if paid:
        create_test_payment(s, create_test_receipt(s).id, student.id, paid, enrollment_id=enr.id)
    for _ in range(attended):
        create_test_attendance(s, student.id, session_row.id, enr.id)
    return student, enr


def _group(s, level_sessions=5):
    course = create_test_course(s)
    group = create_test_group(s, course_id=course.id, level_number=1)
    create_test_group_level(s, group_id=group.id, level_number=1, course_id=course.id, sessions_planned=level_sessions)
    return group, create_test_session(s, group_id=group.id, level_number=1, session_number=1)


def _summary(client, headers, group_id, suffix=""):
    r = client.get(f"/api/v1/enrollments/group/{group_id}/students-summary{suffix}", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["data"]


def test_group_summary_pinned(client_with_uow, override_auth, mock_admin_headers, uow):
    s = uow.session
    group, sess = _group(s)
    st_paid, en_paid = _enroll(s, group, sess, 1, paid=500, attended=1)
    st_part, en_part = _enroll(s, group, sess, 2, paid=200)
    st_none, en_none = _enroll(s, group, sess, 3, amount_due=0)
    _, en_drop = _enroll(s, group, sess, 4)
    en_drop.status = "dropped"
    s.add(en_drop)
    s.commit()
    _enroll(s, group, sess, 5, level=2)  # other level: excluded without ?level=

    data = {row["enrollment_id"]: row for row in _summary(client_with_uow, mock_admin_headers, group.id)}

    assert set(data) == {en_paid.id, en_part.id, en_none.id}
    assert data[en_paid.id] == {
        "student_id": st_paid.id, "student_name": st_paid.full_name, "enrollment_id": en_paid.id,
        "level_number": 1, "status": "active", "sessions_attended": 1, "sessions_total": 5,
        "payment_status": data[en_paid.id]["payment_status"], "amount_remaining": 0.0,
        "amount_due": 500.0, "discount_applied": 0.0,
    }
    assert data[en_paid.id]["payment_status"] == "paid"
    assert (data[en_part.id]["payment_status"], data[en_part.id]["amount_remaining"]) == ("partially_paid", 300.0)
    assert data[en_part.id]["sessions_attended"] == 0
    other = {r["enrollment_id"]: r for r in _summary(client_with_uow, mock_admin_headers, group.id, "?level=2")}
    assert [r["sessions_total"] for r in other.values()] == [0]  # no group_levels row for level 2


def test_group_summary_query_count_flat(client_with_uow, override_auth, mock_admin_headers, uow):
    s = uow.session

    def run(n):
        group, sess = _group(s)
        for i in range(n):
            _enroll(s, group, sess, i, paid=100, attended=1)
        with count_queries() as q:
            assert len(_summary(client_with_uow, mock_admin_headers, group.id)) == n
        return len(q)

    small, large = run(2), run(6)
    assert large == small, (small, large)


def _history(client, headers, student_id):
    r = client.get(f"/api/v1/enrollments/student/{student_id}", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["data"]


def _student_with_groups(s, k):
    first_group, sess = _group(s)
    student, _ = _enroll(s, first_group, sess, 0, paid=100)
    groups = [first_group]
    for i in range(1, k):
        g, _sess = _group(s)
        create_test_enrollment(s, student.id, g.id, level_number=1, amount_due=400 + i)
        groups.append(g)
    return student, groups


def test_student_enrollments_pinned(client_with_uow, override_auth, mock_admin_headers, uow):
    s = uow.session
    student, groups = _student_with_groups(s, 3)

    rows = _history(client_with_uow, mock_admin_headers, student.id)

    assert sorted(r["group_id"] for r in rows) == sorted(g.id for g in groups)
    by_group = {r["group_id"]: r for r in rows}
    first = by_group[groups[0].id]
    assert (first["payment_status"], first["amount_remaining"], first["amount_due"]) == ("partially_paid", 400.0, 500.0)
    assert first["group_name"] == groups[0].name
    assert by_group[groups[2].id]["amount_remaining"] == 402.0
    assert by_group[groups[2].id]["course_name"] is not None


def test_student_enrollments_query_count_flat(client_with_uow, override_auth, mock_admin_headers, uow):
    s = uow.session

    def run(k):
        student, _ = _student_with_groups(s, k)
        with count_queries() as q:
            assert len(_history(client_with_uow, mock_admin_headers, student.id)) == k
        return len(q)

    small, large = run(2), run(6)
    assert large == small, (small, large)


def test_soft_deleted_student_history_is_404(client_with_uow, override_auth, mock_admin_headers, uow):
    s = uow.session
    student, _ = _student_with_groups(s, 1)
    student.deleted_at = utc_now()
    s.add(student)
    s.commit()

    r = client_with_uow.get(f"/api/v1/enrollments/student/{student.id}", headers=mock_admin_headers)

    assert r.status_code == 404
