"""#242: amount_paid updates are atomic and floored; /finance/receipts rejects competition lines."""

import threading
import time
import uuid
from datetime import date

from sqlalchemy import text

from app.db.connection import get_session
from app.db.uow import unit_of_work
from app.modules.competitions import TeamFeeService
from app.modules.competitions.models import Competition, Team, TeamMember
from app.modules.crm.models.student_models import Student


def _tag() -> str:
    return uuid.uuid4().hex[:10]


def _seed(session, due=1000.0, paid=0.0) -> dict:
    comp = Competition(name=f"PA {_tag()}", edition_year=2026, competition_date=date(2026, 5, 1))
    session.add(comp)
    session.flush()
    team = Team(competition_id=comp.id, team_name=f"T {_tag()}", category="Robotics")
    student = Student(full_name=f"PA {_tag()}", phone=f"555{_tag()[:7]}", status="active")
    session.add_all([team, student])
    session.flush()
    member = TeamMember(team_id=team.id, student_id=student.id, amount_due=due, amount_paid=paid)
    session.add(member)
    session.flush()
    return {"comp": comp.id, "team": team.id, "student": student.id, "member": member.id}


def test_refund_never_drives_amount_paid_below_zero(uow):
    ids = _seed(uow.session, paid=100.0)
    TeamFeeService(uow).record_refund(ids["member"], 150.0)
    assert float(uow.session.get(TeamMember, ids["member"]).amount_paid) == 0.0


def test_payment_and_refund_adjust_amount_paid(uow):
    ids = _seed(uow.session)
    svc = TeamFeeService(uow)
    svc.record_payment(ids["member"], 500.0)
    svc.record_refund(ids["member"], 200.0)
    assert float(uow.session.get(TeamMember, ids["member"]).amount_paid) == 300.0


def test_concurrent_payments_are_not_lost():
    with unit_of_work() as u:
        ids = _seed(u.session)
        u.commit()
    try:
        first = unit_of_work().__enter__()
        TeamFeeService(first).record_payment(ids["member"], 500.0)  # holds the row lock

        def second():
            with unit_of_work() as u2:
                TeamFeeService(u2).record_payment(ids["member"], 500.0)  # waits for the lock
                u2.commit()

        t = threading.Thread(target=second)
        t.start()
        time.sleep(0.5)
        first.commit()
        t.join(10)
        with get_session() as s:
            assert float(s.get(TeamMember, ids["member"]).amount_paid) == 1000.0
    finally:
        with get_session() as s:
            s.execute(text("delete from team_members where id = :m"), {"m": ids["member"]})
            s.execute(text("delete from teams where id = :t"), {"t": ids["team"]})
            s.execute(text("delete from competitions where id = :c"), {"c": ids["comp"]})
            s.execute(text("delete from students where id = :s"), {"s": ids["student"]})
            s.commit()


def test_receipts_endpoint_rejects_competition_lines(client_with_uow, mock_admin_headers, override_auth):
    r = client_with_uow.post(
        "/api/v1/finance/receipts",
        headers=mock_admin_headers,
        json={"lines": [{"student_id": 1, "amount": 100, "payment_type": "competition"}]},
    )
    assert r.status_code == 422
    assert "competition fee payment endpoint" in r.text
