"""
app/modules/analytics/services/business_report_service.py
─────────────────────────────────────────────────────────
Builds the daily, weekly and monthly business reports (figures, HTML variables, PDF).
Sending and the delivery ledger belong to notifications' ReportDeliveryService.
"""
from datetime import date, timedelta
from typing import Optional
import asyncio
import calendar
from base64 import b64encode
from html import escape
import logging

from app.db.uow import unit_of_work
from app.modules.analytics.pdf.daily_report_pdf import generate_daily_report_pdf
from app.modules.analytics.repositories.reports_repository import ReportsRepository
from app.modules.analytics.schemas.report_schemas import (
    DailyReportAggregateDTO,
    PeriodReportAggregateDTO,
)
from app.modules.notifications import (
    PreparedReportDelivery,
    ReportDeliveryResult,
    ReportDeliveryService,
    SafeHtml,
)
from app.shared.datetime_utils import cairo_today
from app.shared.exceptions import NotFoundError


logger = logging.getLogger(__name__)

_Prepared = ReportDeliveryResult | tuple[
    PreparedReportDelivery, date, dict, Optional[list[tuple[str, bytes, str]]]
]


class BusinessReportService:
    """Builds the business reports and hands them to the delivery service."""

    def __init__(self, delivery: ReportDeliveryService):
        self._delivery = delivery

    # ── Scheduled Report Methods ─────────────────────────────────────────

    def _prepare_daily_report(self, target_date: Optional[date]) -> _Prepared:
        """Blocking half of the daily report: DB reads, variables, PDF. Run off the event loop."""
        report_date = target_date or cairo_today()
        prepared = self._delivery.prepare("daily_report", report_date)
        if isinstance(prepared, ReportDeliveryResult):
            return prepared

        aggregates = self._fetch_daily_aggregates(report_date)
        variables = self._build_variables(aggregates, report_date)

        # Generate PDF attachment
        pdf_bytes = None
        try:
            pdf_bytes = generate_daily_report_pdf(
                date_str=report_date.strftime("%Y-%m-%d"),
                aggregates=aggregates
            )
            logger.info(f"Generated daily report PDF for {report_date}")
        except Exception as e:
            logger.error(f"Failed to generate daily report PDF: {e}")

        attachments = None
        if pdf_bytes:
            filename = f"daily_report_{report_date.strftime('%Y-%m-%d')}.pdf"
            attachments = [(filename, pdf_bytes, "application/pdf")]

        return prepared, report_date, variables, attachments

    def _prepare_weekly_report(self, target_date: Optional[date]) -> _Prepared:
        """Blocking half of the weekly report: DB reads, variables, PDF. Run off the event loop."""
        report_date = target_date or cairo_today()
        period_start = report_date - timedelta(days=report_date.weekday())
        prepared = self._delivery.prepare("weekly_report", period_start)
        if isinstance(prepared, ReportDeliveryResult):
            return prepared

        week_start = period_start
        completed_week_end = week_start + timedelta(days=6)
        week_end = completed_week_end if completed_week_end < cairo_today() else report_date

        aggregates = self._fetch_weekly_aggregates(week_start, week_end)

        variables = {
            "week_start": week_start.strftime("%Y-%m-%d"),
            "week_end": week_end.strftime("%Y-%m-%d"),
            "total_revenue": f"{aggregates.total_revenue:,.2f}",
            "new_students": aggregates.new_students,
            "attendance_rate": f"{aggregates.attendance_rate:.1f}",
            "new_enrollments": aggregates.new_enrollments,
            "total_sessions": aggregates.total_sessions,
            "debtor_count": aggregates.debtor_count,
            "total_debt": f"{aggregates.total_debt:,.2f}",
            "top_groups": SafeHtml(aggregates.top_groups),
            "revenue_by_course": SafeHtml(aggregates.revenue_by_course),
            "dropped_enrollments": aggregates.dropped_enrollments,
        }

        return prepared, period_start, variables, None

    def _prepare_monthly_report(self, target_date: Optional[date]) -> _Prepared:
        """Blocking half of the monthly report: DB reads, variables, PDF. Run off the event loop."""
        report_date = target_date or cairo_today()
        period_start = report_date.replace(day=1)
        prepared = self._delivery.prepare("monthly_report", period_start)
        if isinstance(prepared, ReportDeliveryResult):
            return prepared

        month_start = period_start
        last_day = calendar.monthrange(month_start.year, month_start.month)[1]
        completed_month_end = date(month_start.year, month_start.month, last_day)
        month_end = completed_month_end if completed_month_end < cairo_today() else report_date

        aggregates = self._fetch_monthly_aggregates(month_start, month_end)

        variables = {
            "month": report_date.strftime("%B %Y"),
            "total_revenue": f"{aggregates.total_revenue:,.2f}",
            "new_enrollments": aggregates.new_enrollments,
            "active_students": aggregates.active_students,
            "total_sessions": aggregates.total_sessions,
            "attendance_rate": f"{aggregates.attendance_rate:.1f}",
            "new_students": aggregates.new_students,
            "dropped_enrollments": aggregates.dropped_enrollments,
            "debtor_count": aggregates.debtor_count,
            "total_debt": f"{aggregates.total_debt:,.2f}",
            "top_courses": SafeHtml(aggregates.top_courses),
            "revenue_breakdown": SafeHtml(aggregates.revenue_breakdown),
        }

        return prepared, period_start, variables, None

    async def send_daily_report(
        self,
        target_date: Optional[date] = None,
        *,
        force: bool = False,
    ) -> ReportDeliveryResult:
        """Daily business summary to all admins."""
        return await self._run_report(self._prepare_daily_report, target_date, force)

    async def send_weekly_report(
        self,
        target_date: Optional[date] = None,
        *,
        force: bool = False,
    ) -> ReportDeliveryResult:
        """Weekly business summary to all admins."""
        return await self._run_report(self._prepare_weekly_report, target_date, force)

    async def send_monthly_report(
        self,
        target_date: Optional[date] = None,
        *,
        force: bool = False,
    ) -> ReportDeliveryResult:
        """Monthly business summary to all admins."""
        return await self._run_report(self._prepare_monthly_report, target_date, force)

    async def _run_report(self, prepare, target_date: Optional[date], force: bool) -> ReportDeliveryResult:
        # DB reads and the reportlab PDF are blocking: keep them off the event loop.
        prepared = await asyncio.to_thread(prepare, target_date)
        if isinstance(prepared, ReportDeliveryResult):
            return prepared
        delivery_prepared, period_start, variables, attachments = prepared
        return await self._delivery.deliver(
            delivery_prepared, period_start, variables,
            attachments=attachments, force=force,
        )

    # ── Public Helpers for Date-Param Endpoints ─────────────────────────

    def get_daily_report_pdf_base64(self, target_date: date) -> tuple[str, str]:
        """Generate PDF and return (date_str, base64_encoded_pdf)."""
        aggregates = self._fetch_daily_aggregates(target_date)
        has_data = self._has_data(aggregates)
        if not has_data:
            raise NotFoundError(f"No data found for {target_date}")
        pdf_bytes = generate_daily_report_pdf(
            date_str=target_date.isoformat(),
            aggregates=aggregates
        )
        return target_date.isoformat(), b64encode(pdf_bytes).decode()

    def get_report_assets(
        self, target_date: date
    ) -> tuple[list[tuple[str, bytes, str]], dict]:
        """Build PDF bytes + variables for async dispatch. Raises NotFoundError if no data."""
        aggregates = self._fetch_daily_aggregates(target_date)
        has_data = self._has_data(aggregates)
        if not has_data:
            raise NotFoundError(f"No data found for {target_date}")

        pdf_bytes = generate_daily_report_pdf(
            date_str=target_date.isoformat(),
            aggregates=aggregates
        )
        filename = f"daily_report_{target_date.isoformat()}.pdf"
        attachments = [(filename, pdf_bytes, "application/pdf")]
        variables = self._build_variables(aggregates, target_date)
        return attachments, variables

    def get_daily_report_data(self, target_date: date) -> DailyReportAggregateDTO:
        """Return aggregate data for a date, raising 404 if empty."""
        aggregates = self._fetch_daily_aggregates(target_date)
        has_data = self._has_data(aggregates)
        if not has_data:
            raise NotFoundError(f"No data found for {target_date}")
        return aggregates

    def _has_data(self, aggregates: DailyReportAggregateDTO) -> bool:
        return (
            aggregates.sessions_held > 0
            or aggregates.payment_count > 0
            or aggregates.new_enrollments > 0
            or aggregates.present_count > 0
            or bool(aggregates.today_unpaid_attendees)
        )

    def _build_variables(
        self, aggregates: DailyReportAggregateDTO, target_date: date
    ) -> dict:
        """Build the template variables dict (shared between all email dispatch modes).

        Produces Precision Engine tonal HTML — no CSS borders for sectioning,
        background-color shifts instead. Renders correctly in Gmail, Outlook,
        and Apple Mail on both desktop and mobile.
        """
        # ── Scalar helpers ───────────────────────────────────────────────
        def _to_html_list(items: list[str]) -> str:
            if not items:
                return "N/A"
            list_items = "".join([f"<li>{escape(item)}</li>" for item in items])
            return f'<ul style="margin: 0; padding-left: 20px;">{list_items}</ul>'

        def _chip(status: str) -> str:
            low = status.lower()
            if low in ("paid", "active", "present", "not_paid"):
                return f'<span class="status-teal">{escape(status)}</span>'
            return f'<span class="status-amber">{escape(status)}</span>'

        payment_methods_list = [f"{method}: {count}" for method, count in aggregates.payment_methods.items()] if aggregates.payment_methods else []
        payment_methods_str = _to_html_list(payment_methods_list)
        instructors_str = _to_html_list(aggregates.instructors_list or [])
        # ── Row helper ───────────────────────────────────────────────────
        def _row_class(idx: int) -> str:
            return 'row-even' if idx % 2 == 0 else 'row-odd'

        # ── Session-3 Unpaid Students Section (Yesterday) ────────────────
        debtors_section = ""
        if aggregates.today_unpaid_attendees:
            rows = ""
            for i, u in enumerate(aggregates.today_unpaid_attendees):
                rows += (
                    f'<tr class="{_row_class(i)}">'
                    f'<td style="padding: 6px 10px;">{escape(u.student_name)}</td>'
                    f'<td style="padding: 6px 10px;">{escape(u.group_name)}</td>'
                    f'<td style="padding: 6px 10px; text-align: right;">{u.amount_owed:,.2f} EGP</td>'
                    f'</tr>'
                )
            debtors_section = f"""
            <div class="section-default" style="background: #f8f9ff; padding: 20px 32px;">
                <h3 class="section-title" style="font-family: 'Space Grotesk', Arial, sans-serif; font-size: 15px; font-weight: 600; color: #0b1c30; margin: 0 0 8px 0;">Session 3 Alert — Yesterday</h3>
                <table class="data-table" style="margin-top: 8px; width: 100%; border-collapse: collapse; font-size: 12px;">
                    <tr class="header-row"><td style="padding: 8px 10px; color: #fff; font-weight: 600;">Student</td><td style="padding: 8px 10px; color: #fff; font-weight: 600;">Group</td><td style="padding: 8px 10px; color: #fff; font-weight: 600; text-align: right;">Amount</td></tr>
                    {rows}
                </table>
            </div>"""
        else:
            debtors_section = f"""
            <div class="section-default" style="background: #f8f9ff; padding: 20px 32px;">
                <h3 class="section-title" style="font-family: 'Space Grotesk', Arial, sans-serif; font-size: 15px; font-weight: 600; color: #0b1c30; margin: 0 0 8px 0;">Session 3 Alert — Yesterday</h3>
                <p class="empty-state" style="color: #9ca3af; font-style: italic; font-size: 13px; text-align: center; padding: 16px; background: #ffffff;">{"Data unavailable." if "today_unpaid" in aggregates.unavailable_sections else "No unpaid students in yesterday's session 3 groups."}</p>
            </div>"""

        # ── Cumulative Unpaid Students (3+ Sessions) ────────────────────
        cumulative_debtors_section = ""
        if aggregates.cumulative_unpaid_debtors:
            rows = ""
            for i, u in enumerate(aggregates.cumulative_unpaid_debtors):
                rows += (
                    f'<tr class="{_row_class(i)}">'
                    f'<td style="padding: 6px 10px;">{escape(u.student_name)}</td>'
                    f'<td style="padding: 6px 10px;">{escape(u.group_name)}</td>'
                    f'<td style="padding: 6px 10px; text-align: right;">{u.amount_owed:,.2f} EGP</td>'
                    f'</tr>'
                )
            cumulative_debtors_section = f"""
            <div class="section-white" style="background: #ffffff; padding: 20px 32px;">
                <h3 class="section-title" style="font-family: 'Space Grotesk', Arial, sans-serif; font-size: 15px; font-weight: 600; color: #9a3412; margin: 0 0 8px 0;">Ongoing Debtors (3+ Sessions Attended)</h3>
                <table class="data-table" style="margin-top: 8px; width: 100%; border-collapse: collapse; font-size: 12px;">
                    <tr class="header-row"><td style="padding: 8px 10px; background-color: #b45309; color: #fff; font-weight: 600;">Student</td><td style="padding: 8px 10px; background-color: #b45309; color: #fff; font-weight: 600;">Group</td><td style="padding: 8px 10px; background-color: #b45309; color: #fff; font-weight: 600; text-align: right;">Amount Owed</td></tr>
                    {rows}
                </table>
            </div>"""
        else:
            cumulative_debtors_section = f"""
            <div class="section-white" style="background: #ffffff; padding: 20px 32px;">
                <h3 class="section-title" style="font-family: 'Space Grotesk', Arial, sans-serif; font-size: 15px; font-weight: 600; color: #9a3412; margin: 0 0 8px 0;">Ongoing Debtors (3+ Sessions Attended)</h3>
                <p class="empty-state" style="color: #9ca3af; font-style: italic; font-size: 13px; text-align: center; padding: 16px; background: #f8f9ff;">{"Data unavailable." if "cumulative_unpaid" in aggregates.unavailable_sections else "No students with 3+ sessions currently have unpaid balances."}</p>
            </div>"""

        # ── Tomorrow Preview Section ──────────────────────────────────────
        tomorrow_preview_section = ""
        if aggregates.tomorrow_preview.has_sessions or aggregates.tomorrow_preview.unpaid_attendees:
            preview = aggregates.tomorrow_preview
            unpaid_rows = ""
            for i, u in enumerate(preview.unpaid_attendees):
                unpaid_rows += (
                    f'<tr class="{_row_class(i)}">'
                    f'<td style="padding: 6px 10px;">{escape(u.student_name)}</td>'
                    f'<td style="padding: 6px 10px;">{escape(u.group_name)}</td>'
                    f'<td style="padding: 6px 10px; text-align: right;">{u.amount_owed:,.2f} EGP</td>'
                    f'<td style="padding: 6px 10px;">{_chip(u.payment_status)}</td>'
                    f'</tr>'
                )
            unpaid_section = ""
            if unpaid_rows:
                unpaid_section = f"""
                <p style="font-size: 12px; font-weight: 600; color: #9a3412; margin: 10px 0 4px 0;">&nbsp;Unpaid attendees for tomorrow:</p>
                <table class="data-table" style="margin-top: 4px; width: 100%; border-collapse: collapse; font-size: 12px;">
                    <tr class="header-row"><td style="padding: 8px 10px; color: #fff; font-weight: 600;">Student</td><td style="padding: 8px 10px; color: #fff; font-weight: 600;">Group</td><td style="padding: 8px 10px; color: #fff; font-weight: 600; text-align: right;">Amount</td><td style="padding: 8px 10px; color: #fff; font-weight: 600;">Status</td></tr>
                    {unpaid_rows}
                </table>"""

            tomorrow_preview_section = f"""
            <div class="section-white" style="background: #ffffff; padding: 20px 32px;">
                <h3 class="section-title" style="font-family: 'Space Grotesk', Arial, sans-serif; font-size: 15px; font-weight: 600; color: #0b1c30; margin: 0 0 8px 0;">Tomorrow&#39;s Preview</h3>
                <div style="display: flex; gap: 16px; flex-wrap: wrap; margin-bottom: 8px;">
                    <span style="font-size: 12px; color: #6b7280;"><strong style="color: #0b1c30;">{preview.session_count}</strong> session{'s' if preview.session_count != 1 else ''}</span>
                    <span style="font-size: 12px; color: #6b7280;"><strong style="color: #0b1c30;">{preview.expected_student_count}</strong> expected student{'s' if preview.expected_student_count != 1 else ''}</span>
                </div>
                {unpaid_section}
            </div>"""
        else:
            tomorrow_preview_section = f"""
            <div class="section-white" style="background: #ffffff; padding: 20px 32px;">
                <h3 class="section-title" style="font-family: 'Space Grotesk', Arial, sans-serif; font-size: 15px; font-weight: 600; color: #0b1c30; margin: 0 0 8px 0;">Tomorrow&#39;s Preview</h3>
                <p class="empty-state" style="color: #9ca3af; font-style: italic; font-size: 13px; text-align: center; padding: 16px; background: #ffffff;">{"Data unavailable." if "tomorrow_preview" in aggregates.unavailable_sections else "No sessions scheduled tomorrow."}</p>
            </div>"""

        # ── Payment Breakdown (merged & grouped) ─────────────────────────
        payment_details_html = ""
        if aggregates.payments_by_type:
            rows_html = ""
            row_counter = 0
            grand_total = 0.0

            for ptype_group in aggregates.payments_by_type:
                count_label = f"{ptype_group.count} payment{'s' if ptype_group.count != 1 else ''}"
                rows_html += (
                    f'<tr class="group-header">'
                    f'<td colspan="3" style="padding: 8px 10px; font-weight: 600; font-size: 12px; background: #e5eeff;">'
                    f'{escape(ptype_group.payment_type)} &mdash; {count_label} &mdash; '
                    f'Subtotal: {ptype_group.subtotal:,.2f} EGP</td></tr>'
                )
                for payment in ptype_group.items:
                    rc = _row_class(row_counter)
                    rows_html += (
                        f'<tr class="{rc}">'
                        f'<td style="padding: 8px 10px; font-size: 12px;">{escape(payment.student_name)}</td>'
                        f'<td style="padding: 8px 10px; font-size: 12px;">{escape(payment.group_name)}</td>'
                        f'<td style="padding: 8px 10px; font-size: 12px; text-align: right;">{payment.amount:,.2f} EGP</td>'
                        f'</tr>'
                    )
                    row_counter += 1
                grand_total += ptype_group.subtotal

            rows_html += (
                f'<tr class="total-row">'
                f'<td colspan="3" style="padding: 10px; font-weight: 700; text-align: center; font-size: 13px; background: #131b2e; color: #ffffff;">'
                f'Total Revenue: {grand_total:,.2f} EGP</td></tr>'
            )

            payment_details_html = f"""
            <div class="section-default" style="background: #f8f9ff; padding: 20px 32px;">
                <h3 class="section-title" style="font-family: 'Space Grotesk', Arial, sans-serif; font-size: 15px; font-weight: 600; color: #0b1c30; margin: 0 0 12px 0;">Payment Breakdown</h3>
                <table class="data-table" style="width: 100%; border-collapse: collapse; font-size: 12px;">
                    <tr class="header-row">
                        <td style="padding: 8px 10px; color: #fff; font-weight: 600;">Student</td>
                        <td style="padding: 8px 10px; color: #fff; font-weight: 600;">Group</td>
                        <td style="padding: 8px 10px; color: #fff; font-weight: 600; text-align: right;">Amount</td>
                    </tr>
                    {rows_html}
                </table>
            </div>"""
        elif aggregates.payment_details:
            rows_html = ""
            for i, payment in enumerate(aggregates.payment_details):
                rc = _row_class(i)
                rows_html += (
                    f'<tr class="{rc}">'
                    f'<td style="padding: 8px 10px; font-size: 12px;">{escape(payment.student_name)}</td>'
                    f'<td style="padding: 8px 10px; font-size: 12px;">{escape(payment.group_name)}</td>'
                    f'<td style="padding: 8px 10px; font-size: 12px; text-align: right;">{payment.amount:,.2f} EGP</td>'
                    f'<td style="padding: 8px 10px; font-size: 12px;">{_chip(payment.payment_type)}</td>'
                    f'</tr>'
                )
            payment_details_html = f"""
            <div class="section-default" style="background: #f8f9ff; padding: 20px 32px;">
                <h3 class="section-title" style="font-family: 'Space Grotesk', Arial, sans-serif; font-size: 15px; font-weight: 600; color: #0b1c30; margin: 0 0 12px 0;">Payment Details</h3>
                <table class="data-table" style="width: 100%; border-collapse: collapse; font-size: 12px;">
                    <tr class="header-row">
                        <td style="padding: 8px 10px; color: #fff; font-weight: 600;">Student</td>
                        <td style="padding: 8px 10px; color: #fff; font-weight: 600;">Group</td>
                        <td style="padding: 8px 10px; color: #fff; font-weight: 600; text-align: right;">Amount</td>
                        <td style="padding: 8px 10px; color: #fff; font-weight: 600;">Type</td>
                    </tr>
                    {rows_html}
                </table>
            </div>"""
        else:
            payment_details_html = """<div class="section-default" style="background: #f8f9ff; padding: 20px 32px;"><p class="empty-state" style="color: #9ca3af; font-style: italic; font-size: 13px; text-align: center; padding: 16px; background: #ffffff;">No payments recorded today.</p></div>"""

        # ── Session Attendance Details ────────────────────────────────────
        session_details_html = ""
        if aggregates.session_details:
            session_rows = ""
            for i, s in enumerate(aggregates.session_details):
                rc = _row_class(i)
                present_list = [n.strip() for n in s.student_names_present.split(",") if n.strip()] if s.student_names_present else []
                absent_list = [n.strip() for n in s.student_names_absent.split(",") if n.strip()] if s.student_names_absent else []

                display_time = s.session_time or "—"

                session_rows += (
                    f'<tr class="{rc}">'
                    f'<td style="padding: 8px 10px; font-size: 12px;">{escape(s.instructor_name)}</td>'
                    f'<td style="padding: 8px 10px; font-size: 12px; text-align: center;">{display_time}</td>'
                    f'<td style="padding: 8px 10px; font-size: 12px; text-align: center;">{s.present_count}</td>'
                    f'<td style="padding: 8px 10px; font-size: 12px; text-align: center;">{s.absent_count}</td>'
                    f'<td style="padding: 8px 10px; font-size: 12px; text-align: center;">{s.cancelled_count}</td>'
                    f'<td style="padding: 8px 10px; font-size: 12px;">{_to_html_list(present_list) if present_list else "—"}</td>'
                    f'<td style="padding: 8px 10px; font-size: 12px;">{_to_html_list(absent_list) if absent_list else "—"}</td>'
                    f'</tr>'
                )
            session_details_html = f"""
            <div class="section-white" style="background: #ffffff; padding: 20px 32px;">
                <h3 class="section-title" style="font-family: 'Space Grotesk', Arial, sans-serif; font-size: 15px; font-weight: 600; color: #0b1c30; margin: 0 0 12px 0;">Session Attendance Details</h3>
                <table class="data-table" style="width: 100%; border-collapse: collapse; font-size: 12px;">
                    <tr class="header-row">
                        <td style="padding: 8px 10px; color: #fff; font-weight: 600;">Instructor</td>
                        <td style="padding: 8px 10px; color: #fff; font-weight: 600; text-align: center;">Time</td>
                        <td style="padding: 8px 10px; color: #fff; font-weight: 600; text-align: center;">P</td>
                        <td style="padding: 8px 10px; color: #fff; font-weight: 600; text-align: center;">A</td>
                        <td style="padding: 8px 10px; color: #fff; font-weight: 600; text-align: center;">C</td>
                        <td style="padding: 8px 10px; color: #fff; font-weight: 600;">Present</td>
                        <td style="padding: 8px 10px; color: #fff; font-weight: 600;">Absent</td>
                    </tr>
                    {session_rows}
                </table>
            </div>"""
        else:
            session_details_html = """<div class="section-white" style="background: #ffffff; padding: 20px 32px;"><p class="empty-state" style="color: #9ca3af; font-style: italic; font-size: 13px; text-align: center; padding: 16px; background: #ffffff;">No completed sessions today.</p></div>"""

        # ── Instructor Summary ───────────────────────────────────────────
        instructor_summary_html = ""
        if aggregates.instructor_summary:
            instructor_rows = ""
            for i, item in enumerate(aggregates.instructor_summary):
                rc = _row_class(i)
                instructor_rows += (
                    f'<tr class="{rc}">'
                    f'<td style="padding: 8px 10px; font-size: 12px;">{escape(item.instructor_name)}</td>'
                    f'<td style="padding: 8px 10px; font-size: 12px; text-align: right;">{item.session_count}</td>'
                    f'</tr>'
                )
            instructor_summary_html = f"""
            <div class="section-default" style="background: #f8f9ff; padding: 20px 32px;">
                <h3 class="section-title" style="font-family: 'Space Grotesk', Arial, sans-serif; font-size: 15px; font-weight: 600; color: #0b1c30; margin: 0 0 12px 0;">Instructor Summary</h3>
                <table class="data-table" style="width: 100%; border-collapse: collapse; font-size: 12px;">
                    <tr class="header-row">
                        <td style="padding: 8px 10px; color: #fff; font-weight: 600;">Instructor</td>
                        <td style="padding: 8px 10px; color: #fff; font-weight: 600; text-align: right;">Sessions</td>
                    </tr>
                    {instructor_rows}
                </table>
            </div>"""
        else:
            instructor_summary_html = """<div class="section-default" style="background: #f8f9ff; padding: 20px 32px;"><p class="empty-state" style="color: #9ca3af; font-style: italic; font-size: 13px; text-align: center; padding: 16px; background: #ffffff;">No instructor summary available.</p></div>"""

        return {
            "date": target_date.isoformat(),
            "total_revenue": f"{aggregates.total_revenue:,.2f}",
            "new_enrollments": aggregates.new_enrollments,
            "sessions_held": aggregates.sessions_held,
            "absent_count": aggregates.absent_count,
            "payment_count": aggregates.payment_count,
            "payment_methods": SafeHtml(payment_methods_str),
            "payment_details": SafeHtml(payment_details_html),
            "instructors_list": SafeHtml(instructors_str),
            "attendance_rate": f"{aggregates.attendance_rate:.1%}",
            "session_details": SafeHtml(session_details_html),
            "instructor_summary": SafeHtml(instructor_summary_html),
            "payments_by_type": "",
            "debtors_section": SafeHtml(debtors_section),
            "cumulative_debtors_section": SafeHtml(cumulative_debtors_section),
            "tomorrow_preview_section": SafeHtml(tomorrow_preview_section),
        }

    # ── Private Helpers ──────────────────────────────────────────────────
    
    def _fetch_daily_aggregates(self, target_date: date) -> DailyReportAggregateDTO:
        """Fetch daily metrics with debtors data and tomorrow preview."""
        with unit_of_work() as uow:
            repo = ReportsRepository(uow.session)
            aggregates = repo.get_daily_aggregates(target_date)

            # Each section runs in a SAVEPOINT so one failure cannot abort the later ones.
            try:
                with uow.session.begin_nested():
                    aggregates.today_unpaid_attendees = repo.fetch_session3_unpaid(target_date)
            except Exception as e:
                logger.warning(f"Could not fetch session-3 unpaid attendees: {e}")
                aggregates.today_unpaid_attendees = []
                aggregates.unavailable_sections.append("today_unpaid")

            try:
                with uow.session.begin_nested():
                    aggregates.cumulative_unpaid_debtors = repo.fetch_cumulative_unpaid(target_date)
            except Exception as e:
                logger.warning(f"Could not fetch cumulative unpaid attendees: {e}")
                aggregates.cumulative_unpaid_debtors = []
                aggregates.unavailable_sections.append("cumulative_unpaid")

            try:
                with uow.session.begin_nested():
                    aggregates.tomorrow_preview = repo.fetch_tomorrow_preview(target_date)
            except Exception as e:
                logger.warning(f"Could not fetch tomorrow preview: {e}")
                aggregates.unavailable_sections.append("tomorrow_preview")

            return aggregates

    
    def _fetch_weekly_aggregates(self, week_start: date, week_end: date) -> PeriodReportAggregateDTO:
        """Fetch enriched weekly metrics."""
        with unit_of_work() as uow:
            return ReportsRepository(uow.session).get_weekly_aggregates(week_start, week_end)
    
    def _fetch_monthly_aggregates(self, month_start: date, month_end: date) -> PeriodReportAggregateDTO:
        """Fetch enriched monthly metrics."""
        with unit_of_work() as uow:
            return ReportsRepository(uow.session).get_monthly_aggregates(month_start, month_end)
