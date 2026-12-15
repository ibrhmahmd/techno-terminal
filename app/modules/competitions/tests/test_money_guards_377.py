"""#377: negative fees, duplicate competitions, unknown coach/group. Rollback-only ``uow``."""

import uuid
from datetime import date

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.modules.competitions.models import Competition, Team, TeamMember
from app.modules.crm.models.student_models import Student
from app.testing.db_helpers import create_test_employee


@pytest.fixture
def noop_notifications(app):
    from app.testing.noop_notifiers import noop_notifiers

    with noop_notifiers(app) as stub:
        yield stub


@pytest.fixture
def api(client_with_uow, override_auth, mock_admin_headers, noop_notifications):
    client_with_uow.headers.update(mock_admin_headers)
    return client_with_uow


def _tag() -> str:
    return uuid.uuid4().hex[:10]


def _comp(s, **kw) -> Competition:
    c = Competition(
        name=kw.pop("name", f"C {_tag()}"),
        edition_year=kw.pop("edition_year", 2026),
        competition_date=date(2026, 5, 1),
        fee_per_student=100.0,
        **kw,
    )
    s.add(c)
    s.flush()
    return c


def _team(s, comp_id) -> Team:
    t = Team(competition_id=comp_id, team_name=f"T {_tag()}", category="Robotics")
    s.add(t)
    s.flush()
    return t


def _student(s) -> Student:
    st = Student(full_name=f"S {_tag()}", phone=f"555{_tag()[:7]}", status="active")
    s.add(st)
    s.flush()
    return st


# -- non-negative fees -----------------------------------------------------------

def test_create_competition_negative_fee_is_422(api):
    r = api.post("/api/v1/competitions", json={"name": f"N {_tag()}", "fee_per_student": -1})
    assert r.status_code == 422


def test_register_negative_student_fee_is_422(api, uow):
    comp = _comp(uow.session)
    st = _student(uow.session)
    r = api.post("/api/v1/teams", json={
        "competition_id": comp.id, "team_name": f"T {_tag()}", "category": "Robotics",
        "student_ids": [st.id], "student_fees": {str(st.id): -50},
    })
    assert r.status_code == 422


def test_add_member_negative_amount_due_is_422(api, uow):
    team = _team(uow.session, _comp(uow.session).id)
    st = _student(uow.session)
    r = api.post(f"/api/v1/teams/{team.id}/members", json={"student_id": st.id, "amount_due": -5})
    assert r.status_code == 422


def test_db_rejects_paid_above_due(uow):
    s = uow.session
    team = _team(s, _comp(s).id)
    st = _student(s)
    m = TeamMember(team_id=team.id, student_id=st.id, amount_due=100.0, amount_paid=0.0)
    s.add(m)
    s.flush()
    with pytest.raises(IntegrityError, match="team_members_paid_le_due"):
        with s.begin_nested():
            s.execute(text("UPDATE team_members SET amount_paid = 150 WHERE id = :i"), {"i": m.id})


# -- duplicate competition -------------------------------------------------------

def test_create_duplicate_competition_is_409(api):
    body = {"name": f"D {_tag()}", "competition_date": "2027-03-10"}
    assert api.post("/api/v1/competitions", json=body).status_code == 201
    r = api.post("/api/v1/competitions", json=body)
    assert r.status_code == 409


def test_patch_competition_into_existing_name_is_409(api, uow):
    a = _comp(uow.session)
    b = _comp(uow.session)
    r = api.patch(f"/api/v1/competitions/{b.id}", json={"name": a.name})
    assert r.status_code == 409


def test_patch_competition_keeping_own_name_is_ok(api, uow):
    a = _comp(uow.session)
    r = api.patch(f"/api/v1/competitions/{a.id}", json={"name": a.name, "location": "Giza"})
    assert r.status_code == 200


# -- unknown coach / group -------------------------------------------------------

def _register(api, comp, **extra):
    st = extra.pop("_student")
    return api.post("/api/v1/teams", json={
        "competition_id": comp.id, "team_name": f"T {_tag()}", "category": "Robotics",
        "student_ids": [st.id], **extra,
    })


def test_register_unknown_coach_is_404(api, uow):
    r = _register(api, _comp(uow.session), _student=_student(uow.session), coach_id=999999999)
    assert r.status_code == 404


def test_register_unknown_group_is_404(api, uow):
    r = _register(api, _comp(uow.session), _student=_student(uow.session), group_id=999999999)
    assert r.status_code == 404


def test_register_known_coach_is_201(api, uow):
    coach = create_test_employee(uow.session)
    r = _register(api, _comp(uow.session), _student=_student(uow.session), coach_id=coach.id)
    assert r.status_code == 201


@pytest.mark.parametrize("field", ["coach_id", "group_id"])
def test_patch_team_unknown_reference_is_404(api, uow, field):
    team = _team(uow.session, _comp(uow.session).id)
    r = api.patch(f"/api/v1/teams/{team.id}", json={field: 999999999})
    assert r.status_code == 404
