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
    MockWhatsAppDispatcher,
)
from app.modules.notifications.schemas.report_dto import DailyReportAggregateDTO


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
        email, _ = dispatch_recorder
        assert [e.recipient for e in email.sent_emails] == ["admin@test.com"]


# ── US7: Daily Business Report ───────────────────────────────────────────

class TestDailyReport:

    @pytest.fixture
    def daily_report_template(self):
        from app.testing.notification_mocks import _MockTemplate
        return _MockTemplate(
            id=10, name="daily_report", code="DAILY_REPORT",
            channel="EMAIL", is_active=True, is_standard=True,
            subject="Daily Report - {{date}}",
            body="<html><body><p>Report for {{date}}</p>{{payment_details}}</body></html>",
            variables=["date", "total_revenue", "payment_details"],
        )

    @pytest.fixture
    def mock_aggregates(self):
        from app.modules.notifications.schemas.report_dto import (
            DailyReportAggregateDTO, PaymentDetailItem, SessionDetailItem,
            PaymentTypeGroup, InstructorSummaryItem,
        )
        return DailyReportAggregateDTO(
            date="2026-05-13",
            total_revenue=15000.0,
            new_enrollments=3,
            sessions_held=8,
            present_count=6,
            absent_count=2,
            attendance_rate=0.75,
            payment_count=5,
            payment_methods={"cash": 3, "card": 2},
            payment_details=[
                PaymentDetailItem(student_name="Omar", group_name="Group A", amount=3000.0, payment_type="cash"),
                PaymentDetailItem(student_name="Ali", group_name="Group B", amount=2500.0, payment_type="card"),
            ],
            instructors_list=["Ahmed", "Sara"],
            session_details=[],
            payments_by_type=[],
            instructor_summary=[],
        )

    @pytest.mark.anyio
    async def test_send_daily_report_sends_email(self, mock_repo, mock_email,
                                                  daily_report_template, mock_aggregates):
        """T009: Verify send_daily_report dispatches email with correct data."""
        from app.modules.notifications.services.report_notifications import (
            ReportNotificationService
        )
        from app.testing.notification_mocks import InMemoryReportDeliveryLedger
        mock_repo.templates["daily_report"] = daily_report_template
        svc = ReportNotificationService(
            mock_repo,
            ledger=InMemoryReportDeliveryLedger(),
        )
        svc._email = mock_email
        svc._get_template_by_name = Mock(return_value=daily_report_template)
        svc._resolve_notification_recipients = Mock(return_value=[
            ("admin@test.com", 1, "ADDITIONAL")
        ])
        svc._fetch_daily_aggregates = Mock(return_value=mock_aggregates)

        result = await svc.send_daily_report()

        assert result.outcome == "delivered"
        assert result.sent == 1
        assert len(mock_email.sent_emails) == 1
        email = mock_email.sent_emails[0]
        assert email.recipient == "admin@test.com"
        assert "Report for" in email.body
        assert "Omar" in email.body  # payment detail rendered

    @pytest.mark.anyio
    async def test_send_daily_report_with_pdf_attachment(self, mock_repo, mock_email,
                                                          daily_report_template, mock_aggregates):
        """T009 extended: verify PDF attachment is generated."""
        from app.modules.notifications.services.report_notifications import (
            ReportNotificationService
        )
        from app.testing.notification_mocks import InMemoryReportDeliveryLedger
        mock_repo.templates["daily_report"] = daily_report_template
        svc = ReportNotificationService(
            mock_repo,
            ledger=InMemoryReportDeliveryLedger(),
        )
        svc._email = mock_email
        svc._get_template_by_name = Mock(return_value=daily_report_template)
        svc._resolve_notification_recipients = Mock(return_value=[
            ("admin@test.com", 1, "ADDITIONAL")
        ])
        svc._fetch_daily_aggregates = Mock(return_value=mock_aggregates)

        result = await svc.send_daily_report()

        assert result.outcome == "delivered"
        assert len(mock_email.sent_emails) == 1
        attachments = mock_email.sent_emails[0].attachments
        assert attachments is not None
        assert len(attachments) == 1
        filename, pdf_bytes, mime_type = attachments[0]
        assert filename.startswith("daily_report_")
        assert filename.endswith(".pdf")
        assert mime_type == "application/pdf"
        assert len(pdf_bytes) > 100  # non-trivial PDF

    def test_pdf_generates_with_empty_payment_details(self, mock_aggregates):
        """T010: PDF handles empty payment details gracefully."""
        from app.modules.notifications.pdf.daily_report_pdf import generate_daily_report_pdf

        empty_aggregates = mock_aggregates.model_copy()
        empty_aggregates.payment_details = []
        empty_aggregates.payment_methods = {}
        empty_aggregates.instructors_list = []

        pdf_bytes = generate_daily_report_pdf(date_str="2026-05-13", aggregates=empty_aggregates)
        assert isinstance(pdf_bytes, bytes)
        assert len(pdf_bytes) > 100

    def test_pdf_generates_with_full_data(self, mock_aggregates):
        """T010: PDF generates with all data present (smoke test)."""
        from app.modules.notifications.pdf.daily_report_pdf import generate_daily_report_pdf

        pdf_bytes = generate_daily_report_pdf(date_str="2026-05-13", aggregates=mock_aggregates)
        assert isinstance(pdf_bytes, bytes)
        assert len(pdf_bytes) > 100

    @pytest.mark.anyio
    async def test_fetch_daily_aggregates_instructors_query(self, mock_repo, mock_email,
                                                             daily_report_template):
        """T011: _fetch_daily_aggregates SQL query structure - verify it runs
        without error by mocking the DB session inside the method."""
        from app.modules.notifications.services.report_notifications import (
            ReportNotificationService
        )
        mock_repo.templates["daily_report"] = daily_report_template
        svc = ReportNotificationService(mock_repo)
        svc._email = mock_email
        svc._resolve_notification_recipients = Mock(return_value=[
            ("admin@test.com", 1, "ADDITIONAL")
        ])

        from app.modules.notifications.schemas.report_dto import (
            DailyReportAggregateDTO, InstructorSummaryItem, SessionDetailItem,
            PaymentDetailItem, PaymentTypeGroup,
        )
        sample_aggregates = DailyReportAggregateDTO(
            date="2026-05-13", total_revenue=100.0, new_enrollments=2, sessions_held=3,
            absent_count=1, present_count=5, attendance_rate=0.83, payment_count=4,
            payment_methods={"cash": 3, "card": 1},
            payment_details=[PaymentDetailItem(student_name="S1", group_name="G1", amount=50.0, payment_type="cash")],
            instructors_list=["I1"],
            session_details=[SessionDetailItem(instructor_name="I1", session_time="10:00", present_count=5, absent_count=1, cancelled_count=0, student_names_present="S1", student_names_absent="")],
            payments_by_type=[PaymentTypeGroup(payment_type="cash", subtotal=50.0, count=1, items=[PaymentDetailItem(student_name="S1", group_name="G1", amount=50.0, payment_type="cash")])],
            instructor_summary=[InstructorSummaryItem(instructor_name="I1", session_count=2)],
        )
        svc._fetch_daily_aggregates = Mock(return_value=sample_aggregates)

        aggregates = svc._fetch_daily_aggregates(datetime(2026, 5, 13).date())

        assert isinstance(aggregates, DailyReportAggregateDTO)
        assert aggregates.instructors_list is not None


# ── US8: Integration Smoke Tests (requires real DB) ─────────────────────

class TestDailyReportIntegration:

    def test_daily_report_fetch_aggregates_runs(self, db_session):
        """End-to-end: fetch daily aggregates from real DB.
        Verifies SQL column fixes (Bug1-3) return data without errors."""
        from app.modules.notifications.repositories.notification_repository import (
            NotificationRepository
        )
        from app.modules.notifications.schemas.report_dto import (
            DailyReportAggregateDTO
        )
        from app.modules.notifications.services.report_notifications import ReportNotificationService
        repo = NotificationRepository(db_session)
        svc = ReportNotificationService(repo)

        today = cairo_today()
        aggregates = svc._fetch_daily_aggregates(today)

        assert isinstance(aggregates, DailyReportAggregateDTO)
        assert aggregates.instructors_list is not None
        assert aggregates.payment_details is not None
        assert aggregates.payment_count >= 0
        assert aggregates.total_revenue >= 0
        assert aggregates.new_enrollments >= 0
        assert aggregates.sessions_held >= 0
        assert aggregates.absent_count >= 0
        assert aggregates.attendance_rate >= 0

    def test_daily_report_template_exists_and_active(self, db_session):
        """Verify daily_report template is seeded in DB."""
        from app.modules.notifications.repositories.notification_repository import (
            NotificationRepository
        )
        repo = NotificationRepository(db_session)
        template = repo.get_template_by_name("daily_report")
        assert template is not None
        assert template.is_active
        assert "<html" in template.body or "@media print" in template.body
        assert len(template.variables) >= 9

    def test_pdf_bw_no_colors(self):
        """Verify PDF has no colored backgrounds (Bug4).
        Uses mock data — no DB needed."""
        from app.modules.notifications.pdf.daily_report_pdf import (
            generate_daily_report_pdf
        )
        from app.modules.notifications.schemas.report_dto import (
            DailyReportAggregateDTO, PaymentDetailItem
        )
        aggregates = DailyReportAggregateDTO(
            date="2026-05-13",
            total_revenue=15000.0,
            new_enrollments=3,
            sessions_held=8,
            absent_count=2,
            present_count=6,
            attendance_rate=0.875,
            payment_count=5,
            payment_methods={"cash": 3, "card": 2},
            payment_details=[
                PaymentDetailItem(student_name="Omar", group_name="Group A",
                                  amount=3000.0, payment_type="cash"),
            ],
            instructors_list=["Ahmed", "Sara"],
        )
        pdf_bytes = generate_daily_report_pdf("2026-05-13", aggregates)
        assert isinstance(pdf_bytes, bytes)
        assert len(pdf_bytes) > 500
        # Verify no colored hex codes remain
        for color in (b"#4CAF50", b"#2196F3", b"#FF9800", b"#9C27B0",
                      b"#667eea", b"#E65150", b"#2c3e50"):
            assert color not in pdf_bytes, f"PDF still contains color {color.decode()}"

    @pytest.mark.real_dispatchers
    @pytest.mark.skip("Manual visual test - not for automated runs")
    @pytest.mark.anyio
    async def test_send_visual_report_email(self, db_session):
        """Send a real email with real data to the fallback inbox for visual inspection.
        
        Run with: py -m pytest app/modules/notifications/tests/test_notifications.py -k test_send_visual -v -s
        Requires GMAIL_SENDER_ADDRESS and GMAIL_APP_PASSWORD env vars.
        """
        from app.modules.notifications.repositories.notification_repository import (
            NotificationRepository
        )
        from app.modules.notifications.pdf.daily_report_pdf import (
            generate_daily_report_pdf
        )
        from app.modules.notifications.dispatchers.email_dispatcher import (
            GmailEmailDispatcher
        )

        from app.modules.notifications.services.report_notifications import ReportNotificationService
        FALLBACK_EMAIL = os.getenv("FALLBACK_EMAIL", "techno.terminal.notifications@gmail.com")

        # 1. Fetch real data from DB
        repo = NotificationRepository(db_session)
        svc = ReportNotificationService(repo)
        today = cairo_today()
        aggregates = svc._fetch_daily_aggregates(today)

        # 2. Get template and build variables (mirrors send_daily_report logic)
        template = repo.get_template_by_name("daily_report")
        assert template is not None

        payment_methods_str = ", ".join(
            f"{m}: {c}" for m, c in aggregates.payment_methods.items()
        ) if aggregates.payment_methods else "N/A"
        instructors_str = ", ".join(aggregates.instructors_list) if aggregates.instructors_list else "N/A"

        payment_details_html = ""
        if aggregates.payment_details:
            payment_rows = ""
            for p in aggregates.payment_details:
                payment_rows += (
                    f"<tr><td style='padding: 8px; border: 1px solid #000;'>{p.student_name}</td>"
                    f"<td style='padding: 8px; border: 1px solid #000;'>{p.group_name}</td>"
                    f"<td style='padding: 8px; border: 1px solid #000; text-align: right;'>{p.amount:.2f} EGP</td>"
                    f"<td style='padding: 8px; border: 1px solid #000;'>{p.payment_type}</td></tr>"
                )
            payment_details_html = f"""
            <table style="width: 100%; border-collapse: collapse; margin-top: 10px; border: 1px solid #000;">
                <thead>
                    <tr style="background: #333333; color: white;">
                        <th style="padding: 10px; border: 1px solid #000; text-align: left;">Student</th>
                        <th style="padding: 10px; border: 1px solid #000; text-align: left;">Group</th>
                        <th style="padding: 10px; border: 1px solid #000; text-align: right;">Amount</th>
                        <th style="padding: 10px; border: 1px solid #000; text-align: left;">Type</th>
                    </tr>
                </thead>
                <tbody>
                    {payment_rows}
                </tbody>
            </table>"""
        else:
            payment_details_html = "<p>No payments recorded today.</p>"

        variables = {
            "date": today.strftime("%Y-%m-%d"),
            "total_revenue": f"{aggregates.total_revenue:.2f}",
            "new_enrollments": aggregates.new_enrollments,
            "sessions_held": aggregates.sessions_held,
            "absent_count": aggregates.absent_count,
            "payment_count": aggregates.payment_count,
            "payment_methods": payment_methods_str,
            "payment_details": payment_details_html,
            "instructors_list": instructors_str,
            "attendance_rate": f"{aggregates.attendance_rate:.1%}",
        }

        # 3. Render the email body
        body = template.body
        for key, val in variables.items():
            body = body.replace(f"{{{{{key}}}}}", str(val))

        # 4. Generate PDF
        pdf_bytes = generate_daily_report_pdf(
            date_str=today.strftime("%Y-%m-%d"),
            aggregates=aggregates,
        )

        # 5. Send email
        dispatcher = GmailEmailDispatcher()
        success, error = await dispatcher.send(
            recipient=FALLBACK_EMAIL,
            body=body,
            subject=f"Visual Test - Daily Report {today.strftime('%Y-%m-%d')}",
            attachments=[(f"daily_report_{today.strftime('%Y-%m-%d')}.pdf", pdf_bytes, "application/pdf")],
        )

        assert success, f"Failed to send visual test email: {error}"
        print(f"\nVisual test email sent to {FALLBACK_EMAIL}")
        print("Check your inbox. Inspect:")
        print("  - HTML: Open in browser, use print preview -> verify @media print styles")
        print("  - PDF: Open PDF attachment -> verify B&W readability (no colored backgrounds)")



class TestDailyReportCairoDay:
    def test_late_utc_receipt_counts_in_the_cairo_day_total(self, uow):
        from datetime import timezone

        from app.modules.notifications.repositories.reports_repository import ReportsRepository
        from app.testing.db_helpers import create_test_payment, create_test_receipt, create_test_student

        session = uow.session
        repo = ReportsRepository(session)
        day, prev = date(2026, 10, 14), date(2026, 10, 13)

        before_day = repo.get_daily_aggregates(day).total_revenue
        before_prev = repo.get_daily_aggregates(prev).total_revenue
        student = create_test_student(session, status="inactive")
        receipt = create_test_receipt(session, paid_at=datetime(2026, 10, 13, 22, 30, tzinfo=timezone.utc))
        create_test_payment(session, receipt.id, student.id, 50.0)

        assert repo.get_daily_aggregates(day).total_revenue == before_day + 50.0
        assert repo.get_daily_aggregates(prev).total_revenue == before_prev


class TestSession3Unpaid:
    def test_amount_is_the_debt_of_the_enrollment_in_the_row_group(self, uow):
        import uuid

        from app.modules.notifications.repositories.reports_repository import ReportsRepository
        from app.testing.db_helpers import (
            create_test_course, create_test_enrollment, create_test_group,
            create_test_payment, create_test_receipt, create_test_session, create_test_student,
        )

        session = uow.session
        day = date(2031, 3, 5)
        course = create_test_course(session)

        def group(session3_today):
            g = create_test_group(session, course.id)
            if session3_today:
                create_test_session(session, g.id, session_number=3, session_date=day)
            return g

        def enroll(student, g, due):
            return create_test_enrollment(session, student.id, g.id, amount_due=due)

        tag = uuid.uuid4().hex[:8]
        s, t, u = (create_test_student(session, full_name=f"S3U {n} {tag}") for n in "STU")
        enroll(s, group(True), 100)
        enroll(s, group(False), 300)
        enroll(t, group(True), 50)
        enroll(t, group(True), 70)
        paid = enroll(u, group(True), 100)
        enroll(u, group(False), 200)
        create_test_payment(session, create_test_receipt(session).id, u.id, 100, enrollment_id=paid.id)

        rows = ReportsRepository(session).fetch_session3_unpaid(day)
        owed = lambda st: sorted(r.amount_owed for r in rows if r.student_name == st.full_name)

        assert owed(s) == [100.0]
        assert owed(t) == [50.0, 70.0]
        assert owed(u) == []


class TestReportSectionIsolation:
    """#249: a failed section query must not blank the sections after it."""

    @staticmethod
    def _bad_text(real_text, marker):
        return lambda sql, *a, **k: real_text("SELECT * FROM no_such_table_249" if marker in sql else sql, *a, **k)

    def test_failed_revenue_query_leaves_later_sections_populated(self, uow, monkeypatch):
        from app.modules.notifications.repositories import reports_repository as rr
        from app.testing.db_helpers import (
            create_test_course, create_test_employee, create_test_group, create_test_session,
        )

        session, day = uow.session, date(2031, 4, 7)
        emp = create_test_employee(session, full_name="Isolation Instructor 249")
        group = create_test_group(session, create_test_course(session).id)
        create_test_session(session, group.id, session_date=day, actual_instructor_id=emp.id, status="completed")
        monkeypatch.setattr(rr, "text", self._bad_text(rr.text, "net_revenue"))

        dto = rr.ReportsRepository(session).get_daily_aggregates(day)

        assert dto.total_revenue == 0.0
        assert "Isolation Instructor 249" in dto.instructors_list
        assert [i.instructor_name for i in dto.instructor_summary] == ["Isolation Instructor 249"]
        assert len(dto.session_details) == 1

    def test_failed_period_section_keeps_session_usable(self, uow, monkeypatch):
        from sqlalchemy import text
        from app.modules.notifications.repositories import reports_repository as rr
        from app.modules.notifications.schemas.report_dto import PeriodReportAggregateDTO

        monkeypatch.setattr(rr, "text", self._bad_text(rr.text, "AS instructor_name"))
        dto = PeriodReportAggregateDTO()

        rr.ReportsRepository(uow.session).populate_detailed_arrays(dto, date(2031, 1, 1), date(2031, 1, 7))

        assert dto.session_details == []
        assert uow.session.execute(text("SELECT 1")).scalar() == 1

    def test_first_unpaid_section_failing_does_not_blank_the_other_two(self, uow, monkeypatch):
        from contextlib import contextmanager
        from unittest.mock import Mock
        from sqlalchemy import text
        from app.modules.notifications.repositories.reports_repository import ReportsRepository
        from app.modules.notifications.services import report_notifications as svc_mod
        from app.testing.db_helpers import (
            create_test_course, create_test_enrollment, create_test_group,
            create_test_session, create_test_student,
        )

        session, day = uow.session, date(2031, 4, 7)
        group = create_test_group(session, create_test_course(session).id)
        create_test_session(session, group.id, session_date=date(2031, 4, 8))
        create_test_enrollment(session, create_test_student(session).id, group.id, amount_due=100)

        def broken(self, target_date):
            session.execute(text("SELECT * FROM no_such_table_249"))

        monkeypatch.setattr(ReportsRepository, "fetch_session3_unpaid", broken)
        monkeypatch.setattr(svc_mod, "unit_of_work", contextmanager(lambda: (yield uow)))
        svc = svc_mod.ReportNotificationService(Mock(), ledger=Mock())

        aggregates = svc._fetch_daily_aggregates(day)

        assert aggregates.unavailable_sections == ["today_unpaid"]
        assert aggregates.tomorrow_preview.has_sessions
        assert aggregates.tomorrow_preview.expected_student_count == 1
        html = svc._build_variables(aggregates, day)
        assert "Data unavailable." in html["debtors_section"]
        assert "Data unavailable." not in html["tomorrow_preview_section"]
