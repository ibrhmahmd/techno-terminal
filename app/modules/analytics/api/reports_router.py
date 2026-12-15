import asyncio
import calendar
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.api.deps import require_admin
from app.api.schemas.common import ApiResponse
from app.modules.analytics.api.deps import get_business_report_service
from app.modules.analytics.api.schemas.report_request import (
    DailyReportRequest,
    MonthlyReportRequest,
    WeeklyReportRequest,
)
from app.modules.analytics.services.business_report_service import BusinessReportService
from app.modules.auth.models import User
from app.modules.notifications import ReportDeliveryService, get_report_delivery_service
from app.shared.datetime_utils import cairo_today
from app.shared.exceptions import ValidationError

router = APIRouter()


def _resolve_report_date(target_date: Optional[date]) -> date:
    report_date = target_date or cairo_today()
    if report_date > cairo_today():
        raise ValidationError("Report date cannot be in the future")
    return report_date


@router.post("/reports/daily", response_model=ApiResponse, summary="Trigger daily report")
async def trigger_daily_report(
    body: Optional[DailyReportRequest] = None,
    target_date: Optional[date] = Query(None, description="Report date (ISO format, defaults to today)"),
    _user: User = Depends(require_admin),
    svc: BusinessReportService = Depends(get_business_report_service),
    delivery: ReportDeliveryService = Depends(get_report_delivery_service),
):
    report_date = _resolve_report_date(target_date)
    svc_report = svc

    if body and body.email_recipients:
        attachments, variables = await asyncio.to_thread(
            svc_report.get_report_assets, report_date
        )
        await delivery.queue_to("daily_report", body.email_recipients, variables, attachments)
        return ApiResponse(data=f"Daily report queued for {len(body.email_recipients)} recipient(s)")

    date_str, pdf_b64 = await asyncio.to_thread(
        svc_report.get_daily_report_pdf_base64, report_date
    )

    return ApiResponse(data={"date": date_str, "pdf_base64": pdf_b64})


@router.get("/reports/daily/data", response_model=ApiResponse, summary="Get daily report data as JSON")
async def get_daily_report_data(
    target_date: Optional[date] = Query(None, description="Report date (ISO format, defaults to today)"),
    _user: User = Depends(require_admin),
    svc: BusinessReportService = Depends(get_business_report_service)
):
    report_date = _resolve_report_date(target_date)
    aggregates = await asyncio.to_thread(svc.get_daily_report_data, report_date)
    return ApiResponse(data=aggregates.model_dump())


@router.post("/reports/weekly", response_model=ApiResponse, summary="Trigger weekly report")
async def trigger_weekly_report(
    body: Optional[WeeklyReportRequest] = None,
    target_date: Optional[date] = Query(None, description="Report date (ISO format, defaults to today)"),
    _user: User = Depends(require_admin),
    svc: BusinessReportService = Depends(get_business_report_service)
):
    report_date = _resolve_report_date(target_date)
    
    # We trigger the standard dispatch. Weekly report uses email only.
    await svc.send_weekly_report(target_date=report_date, force=True)
    return ApiResponse(data="Weekly report email queued successfully.")


@router.get("/reports/weekly/data", response_model=ApiResponse, summary="Get weekly report data as JSON")
async def get_weekly_report_data(
    target_date: Optional[date] = Query(None, description="Report date (ISO format, defaults to today)"),
    _user: User = Depends(require_admin),
    svc: BusinessReportService = Depends(get_business_report_service)
):
    report_date = _resolve_report_date(target_date)
    week_start = report_date - timedelta(days=report_date.weekday())
    completed_week_end = week_start + timedelta(days=6)
    week_end = completed_week_end if completed_week_end < cairo_today() else report_date
    aggregates = await asyncio.to_thread(svc._fetch_weekly_aggregates, week_start, week_end)
    return ApiResponse(data=aggregates.model_dump())


@router.post("/reports/monthly", response_model=ApiResponse, summary="Trigger monthly report")
async def trigger_monthly_report(
    body: Optional[MonthlyReportRequest] = None,
    target_date: Optional[date] = Query(None, description="Report date (ISO format, defaults to today)"),
    _user: User = Depends(require_admin),
    svc: BusinessReportService = Depends(get_business_report_service)
):
    report_date = _resolve_report_date(target_date)
    
    await svc.send_monthly_report(target_date=report_date, force=True)
    return ApiResponse(data="Monthly report email queued successfully.")


@router.get("/reports/monthly/data", response_model=ApiResponse, summary="Get monthly report data as JSON")
async def get_monthly_report_data(
    target_date: Optional[date] = Query(None, description="Report date (ISO format, defaults to today)"),
    _user: User = Depends(require_admin),
    svc: BusinessReportService = Depends(get_business_report_service)
):
    report_date = _resolve_report_date(target_date)
    month_start = report_date.replace(day=1)
    last_day = calendar.monthrange(month_start.year, month_start.month)[1]
    completed_month_end = date(month_start.year, month_start.month, last_day)
    month_end = completed_month_end if completed_month_end < cairo_today() else report_date
    aggregates = await asyncio.to_thread(svc._fetch_monthly_aggregates, month_start, month_end)
    return ApiResponse(data=aggregates.model_dump())
