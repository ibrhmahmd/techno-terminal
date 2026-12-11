"""#354: one notification reaches each address once, even when two recipient sources list it."""
import asyncio

from app.db.uow import unit_of_work
from app.modules.notifications.repositories.notification_repository import NotificationRepository
from app.modules.notifications.services.base_notification_service import (
    BaseNotificationService,
    PreparedNotification,
)


def test_send_prepared_sends_each_address_once():
    with unit_of_work() as uow:
        svc = BaseNotificationService(NotificationRepository(uow.session))
    sent = []

    async def record(**kw):
        sent.append((kw["contact"], kw["recipient_type"]))

    svc._dispatch = record
    prepared = PreparedNotification(
        template=object(),
        variables={},
        recipients=[
            ("Owner@Example.com", 5, "EMPLOYEE"),
            ("other@example.com", 9, "ADDITIONAL"),
            (" owner@example.com ", 3, "ADDITIONAL"),  # same address via the configured recipients
        ],
    )

    asyncio.run(svc._send_prepared(prepared))

    assert sent == [("Owner@Example.com", "EMPLOYEE"), ("other@example.com", "ADDITIONAL")]
