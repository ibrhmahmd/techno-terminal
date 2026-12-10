"""Email HTML escapes interpolated text; code-built markup and plain-text channels stay as is."""
from datetime import date
from types import SimpleNamespace

from app.modules.notifications.models.notification_template import NotificationTemplate
from app.modules.notifications.repositories.reports_repository import ReportsRepository
from app.modules.notifications.schemas.report_dto import (
    DailyReportAggregateDTO,
    UnpaidAttendeeItem,
)
from app.modules.notifications.services.base_notification_service import (
    BaseNotificationService,
)
from app.modules.notifications.services.report_notifications import (
    ReportNotificationService,
)
from app.modules.notifications.services.safe_html import SafeHtml

RAW = '<b>x</b> & "q"'
ESCAPED = "&lt;b&gt;x&lt;/b&gt; &amp; &quot;q&quot;"


class _Row:
    group_name = course_name = instructor_name = payment_type = RAW

    def __getattr__(self, name):
        return 0


class _Result:
    def one_or_none(self):
        return _Row()

    def all(self):
        return [_Row()]


class _Savepoint:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def commit(self):
        pass

    def rollback(self):
        pass


class _Session:
    def execute(self, *args, **kwargs):
        return _Result()

    def begin_nested(self):  # report sections run in savepoints (#249)
        return _Savepoint()


def _assert_escaped(html: str) -> None:
    assert ESCAPED in html
    assert RAW not in html
    assert "<table" in html and "<tr><td" in html


def test_weekly_report_tables_escape_names():
    dto = ReportsRepository(_Session()).get_weekly_aggregates(date(2026, 1, 1), date(2026, 1, 7))
    _assert_escaped(dto.top_groups)
    _assert_escaped(dto.revenue_by_course)


def test_monthly_report_tables_escape_names():
    dto = ReportsRepository(_Session()).get_monthly_aggregates(date(2026, 1, 1), date(2026, 1, 31))
    _assert_escaped(dto.top_courses)
    _assert_escaped(dto.revenue_breakdown)


def test_daily_unpaid_tables_escape_names_and_keep_markup():
    item = UnpaidAttendeeItem(
        student_name=RAW, group_name=RAW, amount_owed=5.0, payment_status="not_paid"
    )
    agg = DailyReportAggregateDTO(
        date="2026-01-01", total_revenue=0, new_enrollments=0, sessions_held=0,
        absent_count=0, present_count=0, attendance_rate=0, payment_count=0,
        payment_methods={}, payment_details=[], instructors_list=[RAW],
        today_unpaid_attendees=[item], cumulative_unpaid_debtors=[item],
    )
    svc = ReportNotificationService.__new__(ReportNotificationService)
    variables = svc._build_variables(agg, date(2026, 1, 1))
    for key in ("debtors_section", "cumulative_debtors_section", "instructors_list"):
        assert isinstance(variables[key], SafeHtml)
        assert ESCAPED in variables[key] and RAW not in variables[key]
    assert '<tr class="row-even">' in variables["debtors_section"]


def _render(body: str, variables: dict, *, html: bool) -> str:
    svc = BaseNotificationService.__new__(BaseNotificationService)
    template = NotificationTemplate(name="t", channel="EMAIL", body=body)
    return svc._render_template(template, variables, html=html)


def test_template_substitution_escapes_values_for_email_only():
    variables = {"name": RAW, "table": SafeHtml("<table></table>")}
    assert _render("{{name}} {{table}}", variables, html=True) == f"{ESCAPED} <table></table>"
    assert _render("{{name}}", variables, html=False) == RAW
