"""Pins the transfer_options of GET /academics/groups/{id}/enrollments/all and proves
its query count is flat in the number of candidate groups (#293)."""
from sqlalchemy import text

from app.testing.db_helpers import (
    create_student_with_enrollment,
    create_test_course,
    create_test_group,
)
from app.testing.query_counter import count_queries


def _get(client, headers, group_id):
    r = client.get(f"/api/v1/academics/groups/{group_id}/enrollments/all", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["data"]["transfer_options"]


def _candidate(s, course, *, capacity, active, level=1, group_level=1, status="active"):
    g = create_test_group(s, course_id=course.id, level_number=group_level, max_capacity=capacity, status=status)
    for _ in range(active):
        create_student_with_enrollment(s, g.id, level_number=level, amount_due=100)
    return g


def test_transfer_options_pinned(client_with_uow, override_auth, mock_admin_headers, uow):
    s = uow.session
    course_a, course_b = create_test_course(s), create_test_course(s)
    current = create_test_group(s, course_id=course_a.id)
    full = _candidate(s, course_a, capacity=2, active=3)            # over capacity -> 0
    some = _candidate(s, course_b, capacity=10, active=4)           # 6 left
    empty = _candidate(s, course_b, capacity=None, active=0)        # default 15
    other_level = _candidate(s, course_a, capacity=5, active=2, level=2, group_level=1)  # level 2 not counted
    dropped = _candidate(s, course_a, capacity=5, active=1)
    inactive = _candidate(s, course_a, capacity=5, active=0, status="inactive")  # excluded
    s.execute(text("UPDATE enrollments SET status='dropped' WHERE group_id=:g"), {"g": dropped.id})
    s.commit()

    options = {o["group_id"]: o for o in _get(client_with_uow, mock_admin_headers, current.id)}

    assert current.id not in options
    assert options[full.id] == {"group_id": full.id, "group_name": full.name, "course_name": course_a.name, "available_slots": 0}
    assert options[some.id]["available_slots"] == 6 and options[some.id]["course_name"] == course_b.name
    assert options[empty.id]["available_slots"] == 15
    assert options[other_level.id]["available_slots"] == 5
    assert options[dropped.id]["available_slots"] == 5
    assert inactive.id not in options
    assert all(set(o) == {"group_id", "group_name", "course_name", "available_slots"} for o in options.values())


def test_transfer_options_query_count_flat(client_with_uow, override_auth, mock_admin_headers, uow):
    s = uow.session
    course = create_test_course(s)
    current = create_test_group(s, course_id=course.id)

    def run(extra):
        for _ in range(extra):
            _candidate(s, create_test_course(s), capacity=8, active=1)
        with count_queries() as q:
            _get(client_with_uow, mock_admin_headers, current.id)
        return len(q)

    small = run(2)
    large = run(4)
    assert large == small, (small, large)
