"""#346: the fallback-alert log ends SENT or FAILED, never stuck PENDING."""
import asyncio

import pytest
from sqlmodel import select

from app.db.uow import unit_of_work
from app.modules.notifications.models.notification_log import NotificationLog
from app.modules.notifications.repositories.notification_repository import NotificationRepository
from app.modules.notifications.schemas.fallback_dto import FallbackAlertContext
from app.modules.notifications.services.base_notification_service import BaseNotificationService


class _Email:
    def __init__(self, result):
        self.result = result

    async def send(self, *a, **kw):
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


@pytest.fixture
def svc():
    with unit_of_work() as uow:
        service = BaseNotificationService(NotificationRepository(uow.session))
    ids = []
    yield service, ids
    with unit_of_work() as uow:
        for log in uow.session.exec(select(NotificationLog).where(NotificationLog.id.in_(ids))):
            uow.session.delete(log)
        uow.commit()


def _status(log_id):
    with unit_of_work(keep_loaded=True) as uow:
        row = uow.session.get(NotificationLog, log_id)
        return row.status, row.error_message, row.template_id


@pytest.mark.parametrize("result, expected", [
    ((True, None), ("SENT", None)),
    ((False, "smtp down"), ("FAILED", "smtp down")),
    (RuntimeError("boom"), ("FAILED", "Fallback alert error: boom")),
])
def test_fallback_alert_log_records_the_outcome(svc, result, expected):
    service, ids = svc
    log_id = service._create_log(None, "EMAIL", "EMPLOYEE", -1, "owner@example.com", "b", "Notification Fallback Activated")
    ids.append(log_id)
    assert _status(log_id) == ("PENDING", None, None)

    service._email = _Email(result)
    asyncio.run(service._send_fallback_alert(FallbackAlertContext(notification_type="t"), log_id))

    assert _status(log_id) == (*expected, None)
