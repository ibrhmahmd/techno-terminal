"""#257: SearchRepository.filter_students counts, unpaid flag, SQL paging, Feb-29 age bounds.

Rows are committed (the repo reads through its own session) and isolated by a
uuid-tagged course: every filter here carries ``course_ids=[course.id]``.
"""
from datetime import date

import pytest

from app.modules.crm.repositories.search_repository import SearchRepository
from app.modules.crm.schemas import StudentFilterDTO
from app.testing.db_helpers import (
    create_test_course,
    create_test_enrollment,
    create_test_group,
    create_test_payment,
    create_test_receipt,
    create_test_student,
)


@pytest.fixture
def group(db_session):
    course = create_test_course(db_session)
    return create_test_group(db_session, course_id=course.id)


def _filter(db_session, course_id, **kw):
    return SearchRepository(db_session).filter_students(
        StudentFilterDTO(course_ids=[course_id], **kw)
    )


def _by_id(result):
    return {s.id: s for s in result.students}


def _student(db_session, **kw):
    return create_test_student(db_session, **kw)


def test_active_only_enrollment_count(db_session, group):
    s = _student(db_session)
    for lvl, status in enumerate(["dropped", "dropped", "active"], start=1):
        create_test_enrollment(db_session, s.id, group.id, level_number=lvl, status=status, amount_due=0)

    cid = group.course_id
    assert _by_id(_filter(db_session, cid))[s.id].current_enrollment_count == 1
    assert s.id not in _by_id(_filter(db_session, cid, max_enrollments=0))
    assert s.id in _by_id(_filter(db_session, cid, max_enrollments=1))
    assert s.id in _by_id(_filter(db_session, cid, min_enrollments=1))
    assert s.id not in _by_id(_filter(db_session, cid, min_enrollments=2))


def test_only_dropped_counts_zero(db_session, group):
    s = _student(db_session)
    create_test_enrollment(db_session, s.id, group.id, status="dropped", amount_due=0)
    cid = group.course_id
    assert s.id in _by_id(_filter(db_session, cid, max_enrollments=0))


def _pay(db_session, student, enrollment, amount, discount=0.0):
    receipt = create_test_receipt(db_session)
    create_test_payment(db_session, receipt.id, student.id, amount, enrollment_id=enrollment.id,
                        discount_amount=discount)


def test_unpaid_flag_follows_balance(db_session, group):
    paid, partial, discounted, owing, dropped_owing = (_student(db_session) for _ in range(5))
    e = create_test_enrollment(db_session, paid.id, group.id, amount_due=1000, discount_applied=100)
    _pay(db_session, paid, e, 900)
    e = create_test_enrollment(db_session, partial.id, group.id, amount_due=1000)
    _pay(db_session, partial, e, 400)
    create_test_enrollment(db_session, discounted.id, group.id, amount_due=1000, discount_applied=1000)
    create_test_enrollment(db_session, owing.id, group.id, amount_due=1000)
    create_test_enrollment(db_session, dropped_owing.id, group.id, status="dropped", amount_due=1000)

    cid = group.course_id
    items = _by_id(_filter(db_session, cid))
    assert items[paid.id].has_unpaid_balance is False
    assert items[partial.id].has_unpaid_balance is True
    assert items[discounted.id].has_unpaid_balance is False
    assert items[owing.id].has_unpaid_balance is True
    assert items[dropped_owing.id].has_unpaid_balance is False

    unpaid = _by_id(_filter(db_session, cid, has_any_outstanding_balance=True))
    assert set(unpaid) == {partial.id, owing.id}
    settled = _by_id(_filter(db_session, cid, has_any_outstanding_balance=False))
    assert set(settled) == {paid.id, discounted.id, dropped_owing.id}


def test_paging_total_and_stable_order(db_session, group):
    ids = []
    for _ in range(5):
        s = _student(db_session)
        create_test_enrollment(db_session, s.id, group.id, amount_due=0)
        ids.append(s.id)
    cid = group.course_id

    p1 = _filter(db_session, cid, skip=0, limit=2)
    p2 = _filter(db_session, cid, skip=2, limit=2)
    p3 = _filter(db_session, cid, skip=4, limit=2)
    assert (p1.total, p2.total, p3.total) == (5, 5, 5)
    assert [s.id for s in p1.students + p2.students + p3.students] == sorted(ids)
    assert (p2.skip, p2.limit) == (2, 2)
    beyond = _filter(db_session, cid, skip=10, limit=2)
    assert beyond.students == []
    assert beyond.total == 5


def test_age_filter_on_feb_29(db_session, group, monkeypatch):
    import app.modules.crm.repositories.search_repository as mod
    monkeypatch.setattr(mod, "cairo_today", lambda: date(2028, 2, 29))
    on = _student(db_session, birth_date="2018-02-28")      # turns 10 on 2028-02-28
    not_yet = _student(db_session, birth_date="2018-03-01")  # turns 10 on 2028-03-01
    for s in (on, not_yet):
        create_test_enrollment(db_session, s.id, group.id, amount_due=0)

    cid = group.course_id
    assert set(_by_id(_filter(db_session, cid, min_age=10))) == {on.id}
    assert set(_by_id(_filter(db_session, cid, max_age=9))) == {not_yet.id}
