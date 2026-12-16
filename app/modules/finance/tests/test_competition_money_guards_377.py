"""#377: delete team after a refund, and the row lock on pay. Rollback-only ``uow``."""

import uuid
from datetime import date

import pytest
from sqlalchemy.dialects import postgresql

from app.modules.competitions import TeamService
from app.modules.competitions.models import Competition, Team, TeamMember
from app.modules.crm.models.student_models import Student
from app.modules.finance.repositories.competition_fee_repository import CompetitionFeeRepository
from app.modules.finance.schemas.competition_fee import PayCompetitionFeeInput
from app.modules.finance.services.competition_fee_service import CompetitionFeeService
from app.shared.exceptions import BusinessRuleError


def _seed(s, due=100.0):
    tag = uuid.uuid4().hex[:10]
    comp = Competition(name=f"G {tag}", edition_year=2026, competition_date=date(2026, 5, 1))
    s.add(comp)
    s.flush()
    team = Team(competition_id=comp.id, team_name=f"T {tag}", category="Robotics")
    st = Student(full_name=f"S {tag}", phone=f"555{tag[:7]}", status="active")
    s.add_all([team, st])
    s.flush()
    s.add(TeamMember(team_id=team.id, student_id=st.id, amount_due=due, amount_paid=0.0))
    s.flush()
    return team.id, st.id


def _pay(uow, team_id, student_id, amount):
    return CompetitionFeeService(uow).pay_competition_fee(
        PayCompetitionFeeInput(team_id=team_id, student_id=student_id, amount=amount)
    )


def test_delete_team_after_full_refund_is_409(uow):
    team_id, student_id = _seed(uow.session)
    _pay(uow, team_id, student_id, 40.0)
    CompetitionFeeService(uow).refund_competition_fee(team_id, student_id, 40.0)

    with pytest.raises(BusinessRuleError, match="payment history"):
        TeamService(uow).delete_team(team_id)
    assert uow.session.get(Team, team_id) is not None


def test_pay_reads_member_with_for_update(uow):
    captured = []
    session = uow.session
    orig = session.exec

    def spy(stmt, *a, **kw):
        captured.append(str(stmt.compile(dialect=postgresql.dialect())))
        return orig(stmt, *a, **kw)

    session.exec = spy
    CompetitionFeeRepository(session).get_team_member_for_update(1, 1)
    assert "FOR UPDATE" in captured[0]


def test_pay_more_than_outstanding_is_409(uow):
    team_id, student_id = _seed(uow.session, due=100.0)
    _pay(uow, team_id, student_id, 100.0)
    with pytest.raises(BusinessRuleError, match="exceeds the outstanding"):
        _pay(uow, team_id, student_id, 1.0)
