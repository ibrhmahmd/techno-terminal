"""#362: daily-overview sessions carry their notes, so a dashboard note survives a reload."""
from app.testing.db_helpers import create_minimal_group_bundle


def test_daily_overview_sessions_include_notes(client_with_uow, override_auth, mock_admin_headers, uow):
    s = uow.session
    _, group, _, sessions = create_minimal_group_bundle(s, session_count=2)
    sessions[0].notes = "bring laptops"
    s.add(sessions[0])
    s.commit()

    r = client_with_uow.get(
        f"/api/v1/dashboard/daily-overview?date={sessions[0].session_date.isoformat()}&include_attendance=true",
        headers=mock_admin_headers,
    )

    assert r.status_code == 200
    grp = next(g for g in r.json()["data"]["scheduled_groups"] if g["group_id"] == group.id)
    listed = {x["session_id"]: x for x in grp["current_level"]["sessions"]}
    assert listed[sessions[0].id]["notes"] == "bring laptops"
    assert listed[sessions[1].id]["notes"] is None
