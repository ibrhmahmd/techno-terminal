from datetime import date
from typing import List, Optional
from fastapi import APIRouter, Depends, BackgroundTasks, Query

from app.api.deps import require_admin
from app.modules.notifications.api.deps import (
    get_alert_service,
    get_log_service,
    get_payment_notification_service,
    get_retry_service,
)
from app.api.schemas.common import ApiResponse, PaginatedResponse
from app.modules.auth.models import User
from app.modules.notifications.services.alert_notifications import AlertNotificationService
from app.modules.notifications.services.notification_log_service import NotificationLogService
from app.modules.notifications.services.notification_retry_service import NotificationRetryService
from app.modules.notifications.services.payment_notifications import PaymentNotificationService
from app.modules.notifications.schemas.send_request import SendAbsenceRequest
from app.modules.notifications.schemas.notification_dto import NotificationLogDTO
from app.modules.notifications.constants import (
    LogSortField,
    NotificationChannel,
    NotificationStatus,
    RecipientType,
    SortOrder,
)
from datetime import datetime, time
from app.shared.datetime_utils import CAIRO_TZ

router = APIRouter()

@router.post("/absence", response_model=ApiResponse[str], summary="Trigger absence alert")
def send_absence_alert(
    body: SendAbsenceRequest,
    background_tasks: BackgroundTasks,
    _user: User = Depends(require_admin),
    svc: AlertNotificationService = Depends(get_alert_service)
):
    svc.notify_absence(body.student_id, body.session_name, body.session_date, background_tasks)
    return ApiResponse(data="Absence notification queued")

@router.post("/receipt/{receipt_id}", response_model=ApiResponse[str], summary="Send receipt notification")
def send_receipt_notification(
    receipt_id: int,
    student_id: int,
    amount: str,
    receipt_number: str,
    background_tasks: BackgroundTasks,
    _user: User = Depends(require_admin),
    svc: PaymentNotificationService = Depends(get_payment_notification_service)
):
    svc.notify_payment_received(receipt_id, student_id, amount, receipt_number, background_tasks)
    return ApiResponse(data="Payment receipt notification queued")

@router.get("/logs", response_model=PaginatedResponse[NotificationLogDTO], summary="Get notification logs")
def get_logs(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    status: Optional[NotificationStatus] = Query(None),
    channel: Optional[NotificationChannel] = Query(None),
    search: Optional[str] = Query(None),
    recipient_type: Optional[RecipientType] = Query(None),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    template_id: Optional[int] = Query(None),
    sort_by: LogSortField = Query("created_at"),
    sort_order: SortOrder = Query("desc"),
    _user: User = Depends(require_admin),
    svc: NotificationLogService = Depends(get_log_service)
):
    # Whole business days (Cairo), as timezone-aware datetimes: the column is timestamptz.
    start_dt = datetime.combine(start_date, time.min, tzinfo=CAIRO_TZ) if start_date else None
    end_dt = datetime.combine(end_date, time.max, tzinfo=CAIRO_TZ) if end_date else None

    logs = svc.get_logs(
        limit=limit,
        offset=offset,
        status=status,
        channel=channel,
        search=search,
        recipient_type=recipient_type,
        start_date=start_dt,
        end_date=end_dt,
        template_id=template_id,
        sort_by=sort_by,
        sort_order=sort_order
    )
    total = svc.count_logs(
        status=status,
        channel=channel,
        search=search,
        recipient_type=recipient_type,
        start_date=start_dt,
        end_date=end_dt,
        template_id=template_id
    )
    return PaginatedResponse(
        data=[NotificationLogDTO.model_validate(log) for log in logs],
        total=total,
        skip=offset,
        limit=limit
    )

@router.get("/logs/parent/{parent_id}", response_model=ApiResponse[List[NotificationLogDTO]], summary="Get parent logs")
def get_parent_logs(
    parent_id: int,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    _user: User = Depends(require_admin),
    svc: NotificationLogService = Depends(get_log_service)
):
    logs = svc.get_parent_logs(parent_id, limit=limit, offset=offset)
    return ApiResponse(data=[NotificationLogDTO.model_validate(log) for log in logs])

@router.post("/logs/{log_id}/retry", response_model=ApiResponse[NotificationLogDTO], summary="Retry a failed notification")
async def retry_log(
    log_id: int,
    _user: User = Depends(require_admin),
    svc: NotificationRetryService = Depends(get_retry_service),
):
    return ApiResponse(data=await svc.retry_log(log_id), message="Notification retried")
