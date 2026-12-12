from app.modules.academics.models import GroupLevel, Group, Course
from app.modules.enrollments.models.enrollment_models import Enrollment
from app.modules.enrollments.models import EnrollmentLevelHistory
from app.testing.db_helpers import create_test_course, create_test_group, create_test_employee


class TestGroupLevelsFeature:
    """Tests for Group Level Delete (Undo) and Edit endpoints."""

    def test_edit_level_success(self, client, mock_admin_headers, override_auth, db_session):
        """T012, T013, T014: Edit level details successfully."""
        course1 = create_test_course(db_session)
        course2 = create_test_course(db_session)
        instructor1 = create_test_employee(db_session)
        instructor2 = create_test_employee(db_session)
        group = create_test_group(db_session, course_id=course1.id, instructor_id=instructor1.id, level_number=1)

        level = GroupLevel(group_id=group.id, level_number=1, course_id=course1.id, instructor_id=instructor1.id, status="active")
        db_session.add(level)
        db_session.commit()

        payload = {
            "instructor_id": instructor2.id,
            "course_id": course2.id,
            "price_override": 500.00,
            "notes": "Updated mid-round notes"
        }

        response = client.patch(
            f"/api/v1/academics/groups/{group.id}/levels/1",
            json=payload,
            headers=mock_admin_headers
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["instructor_id"] == instructor2.id
        assert data["data"]["course_id"] == course2.id
        assert float(data["data"]["price_override"]) == 500.00
        assert data["data"]["notes"] == "Updated mid-round notes"

        # Assert DB values updated
        db_session.expire_all()
        db_level = db_session.get(GroupLevel, level.id)
        assert db_level.instructor_id == instructor2.id
        assert db_level.course_id == course2.id
        assert float(db_level.price_override) == 500.00
        assert db_level.notes == "Updated mid-round notes"

        # Assert parent group is UNCHANGED (per spec decision 3)
        db_group = db_session.get(Group, group.id)
        assert db_group.course_id == course1.id

    def test_edit_completed_level_blocked(self, client, mock_admin_headers, override_auth, db_session):
        """Test that editing completed levels is blocked."""
        course = create_test_course(db_session)
        group = create_test_group(db_session, course_id=course.id, level_number=1)
        level = GroupLevel(group_id=group.id, level_number=1, course_id=course.id, status="completed")
        db_session.add(level)
        db_session.commit()

        response = client.patch(
            f"/api/v1/academics/groups/{group.id}/levels/1",
            json={"notes": "Should block"},
            headers=mock_admin_headers
        )
        assert response.status_code == 409
        assert "cannot edit" in response.json()["message"].lower()

    def test_cancel_level_with_reason_and_rollback(self, client, mock_admin_headers, override_auth, db_session):
        """T015, T016, T017: Cancel level with reason and rollback group level_number."""
        course = create_test_course(db_session)
        group = create_test_group(db_session, course_id=course.id, level_number=2)
        level1 = GroupLevel(group_id=group.id, level_number=1, course_id=course.id, status="completed")
        level2 = GroupLevel(group_id=group.id, level_number=2, course_id=course.id, status="active")
        db_session.add(level1)
        db_session.add(level2)
        db_session.commit()

        level2_id = level2.id

        payload = {"reason": "Not enough registrations"}
        response = client.post(
            f"/api/v1/academics/groups/{group.id}/levels/2/cancel",
            json=payload,
            headers=mock_admin_headers
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["status"] == "cancelled"

        # Assert level cancelled in DB
        db_session.expire_all()
        db_level = db_session.get(GroupLevel, level2_id)
        assert db_level.status == "cancelled"
        assert "cancelled" in db_level.notes.lower()

        # Assert group.level_number rolled back to 1
        db_group = db_session.get(Group, group.id)
        assert db_group.level_number == 1


def test_cancel_level_reactivates_previous_level_and_progress_works_again(
    client, mock_admin_headers, override_auth, db_session
):
    """#246: progress L1->L2, cancel L2 -> L1 and its enrollments active, progress succeeds."""
    from sqlmodel import select
    from app.testing.db_helpers import create_test_enrollment, create_test_student

    course = create_test_course(db_session, sessions_per_level=2)
    group = create_test_group(db_session, course_id=course.id, level_number=1)
    db_session.add(GroupLevel(group_id=group.id, level_number=1, course_id=course.id, sessions_planned=2, status="active"))
    db_session.commit()
    student = create_test_student(db_session)
    enr = create_test_enrollment(db_session, student.id, group.id, level_number=1)
    enr_id, group_id = enr.id, group.id

    url = f"/api/v1/academics/groups/{group_id}"
    assert client.post(f"{url}/progress-level", headers=mock_admin_headers, json={}).status_code == 200
    assert client.post(f"{url}/levels/2/cancel", headers=mock_admin_headers, json={}).status_code == 200

    db_session.expire_all()
    level1 = db_session.exec(
        select(GroupLevel).where(GroupLevel.group_id == group_id, GroupLevel.level_number == 1)
    ).one()
    assert level1.status == "active" and level1.effective_to is None
    assert db_session.get(Enrollment, enr_id).status == "active"
    assert db_session.get(Group, group_id).level_number == 1

    assert client.post(f"{url}/progress-level", headers=mock_admin_headers, json={"target_level": 3}).status_code == 200
