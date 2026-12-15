"""
Tests for the Notifications Module.
Covers all 6 user stories with independent test classes.
"""
import pytest
from unittest.mock import Mock, patch, AsyncMock
import os
from datetime import datetime, date
from app.shared.datetime_utils import cairo_today

from app.testing.notification_mocks import (
    MockNotificationRepository,
    MockEmailDispatcher,
)


class _MockSession:
    """Minimal mock session that returns None for .get()."""
    def get(self, model, pk):
        return None
    def exec(self, stmt):
        return _MockResult()
    def add(self, obj):
        pass
    def flush(self):
        pass
    def commit(self):
        pass


class _MockResult:
    def all(self):
        return []
    def first(self):
        return None
    def one(self):
        return 0
    def scalar(self):
        return 0
    def __iter__(self):
        return iter([])


class _MockExecuteResult:
    """Smart mock for session.execute() results — handles iteration, .all(), .one(), .scalar()."""
    def __init__(self, rows=None):
        self._rows = rows or []
    def all(self):
        return self._rows
    def first(self):
        return self._rows[0] if self._rows else None
    def one(self):
        return self._rows[0] if self._rows else 0
    def scalar(self):
        return self._rows[0] if self._rows else 0
    def __iter__(self):
        return iter(self._rows)


@pytest.fixture
def mock_email():
    return MockEmailDispatcher()


@pytest.fixture
def mock_repo():
    return MockNotificationRepository(session=_MockSession())


@pytest.fixture
def enrollment_template():
    from app.testing.notification_mocks import _MockTemplate
    return _MockTemplate(
        id=1, name="enrollment_confirmation", code="ENROLLMENT_CREATED",
        channel="EMAIL", is_active=True, is_standard=True,
        subject="New Enrollment: {{student_name}}",
        body="<p>Student {{student_name}} enrolled in {{group_name}}</p>",
        variables=["student_name", "group_name", "level_number"],
    )


@pytest.fixture
def enrollment_dropped_template():
    from app.testing.notification_mocks import _MockTemplate
    return _MockTemplate(
        id=3, name="enrollment_dropped", code="ENROLLMENT_DROPPED",
        channel="EMAIL", is_active=True, is_standard=True,
        subject="Enrollment Dropped: {{student_name}}",
        body="<p>{{student_name}} dropped: {{reason}}</p>",
        variables=["student_name", "reason"],
    )


@pytest.fixture
def enrollment_transferred_template():
    from app.testing.notification_mocks import _MockTemplate
    return _MockTemplate(
        id=4, name="enrollment_transferred", code="ENROLLMENT_TRANSFERRED",
        channel="EMAIL", is_active=True, is_standard=True,
        subject="Enrollment Transferred: {{student_name}}",
        body="<p>{{student_name}} moved from {{from_group_name}} to {{to_group_name}}</p>",
        variables=["student_name", "from_group_name", "to_group_name"],
    )


# ── US1: Enrollment Notifications ───────────────────────────────────────

class TestEnrollmentNotifications:

    @pytest.mark.anyio
    async def test_enrollment_created_sends_notification(self, mock_repo, mock_email,
                                                          enrollment_template):
        from app.modules.notifications.services.enrollment_notifications import (
            EnrollmentNotificationService
        )
        mock_repo.templates["enrollment_confirmation"] = enrollment_template
        svc = EnrollmentNotificationService(mock_repo)
        svc._email = mock_email
        svc._resolve_notification_recipients = Mock(return_value=[
            ("admin@test.com", 1, "ADDITIONAL")
        ])
        svc._get_group_name = Mock(return_value="Test Group")
        svc._get_instructor_name = Mock(return_value="Test Instructor")
        svc._get_student_name = Mock(return_value="Test Student")

        await svc._process_created(student_id=1, enrollment_id=10, group_id=5, level_number=1)

        assert len(mock_email.sent_emails) == 1
        email = mock_email.sent_emails[0]
        assert email.recipient == "admin@test.com"
        assert "Test Student" in email.body
        assert "Test Group" in email.body

    @pytest.mark.anyio
    async def test_enrollment_created_skips_when_template_inactive(self, mock_repo, mock_email,
                                                                    enrollment_template):
        from app.modules.notifications.services.enrollment_notifications import (
            EnrollmentNotificationService
        )
        enrollment_template.is_active = False
        mock_repo.templates["enrollment_confirmation"] = enrollment_template
        svc = EnrollmentNotificationService(mock_repo)
        svc._email = mock_email
        # The processor reads templates through a fresh DB session, not mock_repo.
        svc._get_template_by_name = Mock(return_value=enrollment_template)

        await svc._process_created(student_id=1, enrollment_id=10, group_id=5, level_number=1)

        assert mock_email.sent_emails == []

    @pytest.mark.anyio
    async def test_enrollment_dropped_sends_notification(self, mock_repo, mock_email,
                                                          enrollment_dropped_template):
        from app.modules.notifications.services.enrollment_notifications import (
            EnrollmentNotificationService
        )
        mock_repo.templates["enrollment_dropped"] = enrollment_dropped_template
        svc = EnrollmentNotificationService(mock_repo)
        svc._email = mock_email
        svc._resolve_notification_recipients = Mock(return_value=[
            ("admin@test.com", 1, "ADDITIONAL")
        ])
        svc._get_student_name = Mock(return_value="Test Student")

        await svc._process_dropped(
            student_id=1, enrollment_id=10, group_id=5,
            reason="Transferred to another center", dropped_by=1,
        )

        assert len(mock_email.sent_emails) == 1
        assert "Transferred to another center" in mock_email.sent_emails[0].body

    @pytest.mark.anyio
    async def test_enrollment_transferred_sends_notification(self, mock_repo, mock_email,
                                                              enrollment_transferred_template):
        from app.modules.notifications.services.enrollment_notifications import (
            EnrollmentNotificationService
        )
        mock_repo.templates["enrollment_transferred"] = enrollment_transferred_template
        svc = EnrollmentNotificationService(mock_repo)
        svc._email = mock_email
        svc._resolve_notification_recipients = Mock(return_value=[
            ("admin@test.com", 1, "ADDITIONAL")
        ])
        svc._get_student_name = Mock(return_value="Test Student")

        await svc._process_transferred(
            student_id=1, from_enrollment_id=10, to_enrollment_id=11,
            from_group_id=5, to_group_id=6, transferred_by=1,
        )

        assert len(mock_email.sent_emails) == 1
        assert "Test Student" in mock_email.sent_emails[0].body

    @pytest.mark.anyio
    async def test_enrollment_notification_respects_recipient_filter(self, mock_repo, mock_email,
                                                                       enrollment_template):
        from app.modules.notifications.services.enrollment_notifications import (
            EnrollmentNotificationService
        )
        mock_repo.templates["enrollment_confirmation"] = enrollment_template
        svc = EnrollmentNotificationService(mock_repo)
        svc._email = mock_email
        svc._resolve_notification_recipients = Mock(return_value=[])
        svc._get_student_name = Mock(return_value="Test Student")
        svc._get_group_name = Mock(return_value="Test Group")
        svc._get_instructor_name = Mock(return_value="Test Instructor")

        await svc._process_created(student_id=1, enrollment_id=10, group_id=5, level_number=1)

        assert len(mock_email.sent_emails) == 0

    @pytest.mark.anyio
    async def test_default_dispatchers_never_reach_smtp(self, mock_repo, enrollment_template,
                                                         dispatch_recorder):
        """#198: a service built with its real dispatchers records the email, never opens SMTP."""
        import smtplib
        from app.modules.notifications.services.enrollment_notifications import (
            EnrollmentNotificationService
        )
        mock_repo.templates["enrollment_confirmation"] = enrollment_template
        svc = EnrollmentNotificationService(mock_repo)
        svc._resolve_notification_recipients = Mock(return_value=[("admin@test.com", 1, "ADDITIONAL")])
        svc._get_group_name = Mock(return_value="Test Group")
        svc._get_instructor_name = Mock(return_value="Test Instructor")
        svc._get_student_name = Mock(return_value="Test Student")

        with patch.object(smtplib, "SMTP_SSL") as smtp_ssl, patch.object(smtplib, "SMTP") as smtp:
            await svc._process_created(student_id=1, enrollment_id=10, group_id=5, level_number=1)

        smtp_ssl.assert_not_called()
        smtp.assert_not_called()
        email = dispatch_recorder
        assert [e.recipient for e in email.sent_emails] == ["admin@test.com"]
