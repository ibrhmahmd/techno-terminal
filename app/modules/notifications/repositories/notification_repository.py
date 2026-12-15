"""
app/modules/notifications/repositories/notification_repository.py
────────────────────────────────────────────────────────────────
Pure data-access layer for the notification domain.

Follows the established repository pattern:
  - Session injected from Unit-of-Work / service layer
  - No business logic
  - ORM in, ORM out
"""
from datetime import datetime, timezone
from typing import Optional, List

from sqlmodel import Session, select, col

from app.modules.notifications.models.notification_template import NotificationTemplate
from app.modules.notifications.models.notification_log import NotificationLog
from sqlalchemy import func, text


class NotificationRepository:
    """Concrete implementation of NotificationRepositoryInterface."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def entity_exists(self, model: type, entity_id: int) -> bool:
        """True if a row of ``model`` (any module's model, ADR-0004 read) has this id."""
        return self._session.get(model, entity_id) is not None

    # ── Templates ────────────────────────────────────────────────────────────

    def get_template_by_name(self, name: str) -> Optional[NotificationTemplate]:
        stmt = select(NotificationTemplate).where(NotificationTemplate.name == name)
        return self._session.exec(stmt).first()

    def get_template_by_id(self, template_id: int) -> Optional[NotificationTemplate]:
        return self._session.get(NotificationTemplate, template_id)

    def get_all_templates(self) -> List[NotificationTemplate]:
        stmt = select(NotificationTemplate).order_by(NotificationTemplate.name)
        return list(self._session.exec(stmt).all())

    def create_template(
        self,
        name: str,
        channel: str,
        body: str,
        variables: List[str],
        subject: Optional[str] = None,
        is_standard: bool = False,
    ) -> NotificationTemplate:
        template = NotificationTemplate(
            name=name,
            channel=channel,
            body=body,
            variables=variables,
            subject=subject,
            is_standard=is_standard,
            created_at=datetime.now(timezone.utc),
        )
        self._session.add(template)
        self._session.flush()
        self._session.refresh(template)
        return template

    def update_template(
        self, template_id: int, **kwargs
    ) -> Optional[NotificationTemplate]:
        template = self._session.get(NotificationTemplate, template_id)
        if not template:
            return None
        for key, val in kwargs.items():
            if hasattr(template, key):
                setattr(template, key, val)
        template.updated_at = datetime.now(timezone.utc)
        self._session.add(template)
        self._session.flush()
        self._session.refresh(template)
        return template

    def delete_template(self, template_id: int) -> bool:
        template = self._session.get(NotificationTemplate, template_id)
        if not template:
            return False
        self._session.delete(template)
        self._session.flush()
        return True

    # ── Logs ─────────────────────────────────────────────────────────────────

    def create_log(
        self,
        template_id: Optional[int],
        channel: str,
        recipient_type: str,
        recipient_id: int,
        recipient_contact: str,
        body: str,
        subject: Optional[str] = None,
    ) -> NotificationLog:
        log = NotificationLog(
            template_id=template_id,
            channel=channel,
            recipient_type=recipient_type,
            recipient_id=recipient_id,
            recipient_contact=recipient_contact,
            body=body,
            subject=subject,
            status="PENDING",
            created_at=datetime.now(timezone.utc),
        )
        self._session.add(log)
        self._session.flush()
        self._session.refresh(log)
        return log

    def get_log(self, log_id: int, for_update: bool = False) -> Optional[NotificationLog]:
        return self._session.get(NotificationLog, log_id, with_for_update=for_update)

    def mark_log_retrying(self, log: NotificationLog) -> None:
        log.status = "PENDING"
        log.error_message = None
        log.retry_count = (log.retry_count or 0) + 1
        self._session.add(log)
        self._session.flush()

    def update_log_status(
        self,
        log_id: int,
        status: str,
        error_message: Optional[str] = None,
    ) -> None:
        log = self._session.get(NotificationLog, log_id)
        if log:
            log.status = status
            log.error_message = error_message
            if status == "SENT":
                log.sent_at = datetime.now(timezone.utc)
            self._session.add(log)
            self._session.flush()

    def get_logs(
        self,
        recipient_type: Optional[str] = None,
        recipient_id: Optional[int] = None,
        status: Optional[str] = None,
        channel: Optional[str] = None,
        search: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        template_id: Optional[int] = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
        limit: int = 50,
        offset: int = 0,
    ) -> List[NotificationLog]:
        stmt = select(NotificationLog)
        if recipient_type:
            stmt = stmt.where(NotificationLog.recipient_type == recipient_type)
        if recipient_id is not None:
            stmt = stmt.where(NotificationLog.recipient_id == recipient_id)
        if status:
            stmt = stmt.where(NotificationLog.status == status)
        if channel:
            stmt = stmt.where(NotificationLog.channel == channel)
        if template_id is not None:
            stmt = stmt.where(NotificationLog.template_id == template_id)
        if start_date:
            stmt = stmt.where(col(NotificationLog.created_at) >= start_date)
        if end_date:
            stmt = stmt.where(col(NotificationLog.created_at) <= end_date)
        if search:
            stmt = stmt.where(
                (col(NotificationLog.recipient_contact).ilike(f"%{search}%")) |
                (col(NotificationLog.subject).ilike(f"%{search}%"))
            )
            
        # sort_by is a LogSortField column name, checked at the API (#141).
        sort_column = getattr(NotificationLog, sort_by)
        if sort_order == "asc":
            stmt = stmt.order_by(sort_column.asc())
        else:
            stmt = stmt.order_by(sort_column.desc())
            
        stmt = stmt.offset(offset).limit(limit)
        return list(self._session.exec(stmt).all())

    def count_logs(
        self,
        recipient_type: Optional[str] = None,
        recipient_id: Optional[int] = None,
        status: Optional[str] = None,
        channel: Optional[str] = None,
        search: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        template_id: Optional[int] = None,
    ) -> int:
        stmt = select(func.count()).select_from(NotificationLog)
        if recipient_type:
            stmt = stmt.where(NotificationLog.recipient_type == recipient_type)
        if recipient_id is not None:
            stmt = stmt.where(NotificationLog.recipient_id == recipient_id)
        if status:
            stmt = stmt.where(NotificationLog.status == status)
        if channel:
            stmt = stmt.where(NotificationLog.channel == channel)
        if template_id is not None:
            stmt = stmt.where(NotificationLog.template_id == template_id)
        if start_date:
            stmt = stmt.where(col(NotificationLog.created_at) >= start_date)
        if end_date:
            stmt = stmt.where(col(NotificationLog.created_at) <= end_date)
        if search:
            stmt = stmt.where(
                (col(NotificationLog.recipient_contact).ilike(f"%{search}%")) |
                (col(NotificationLog.subject).ilike(f"%{search}%"))
            )
        return self._session.exec(stmt).one()

    def get_student_remaining_debt(self, student_id: int) -> float:
        """Positive debt on active enrollments: sum of v_enrollment_balance.amount_remaining."""
        result = self._session.execute(
            text("""
                SELECT COALESCE(SUM(vb.amount_remaining), 0)
                FROM v_enrollment_balance vb
                JOIN enrollments e ON e.id = vb.enrollment_id
                WHERE vb.student_id = :sid AND e.status = 'active'
            """),
            {"sid": student_id},
        ).first()
        return float(result[0] or 0) if result else 0.0
