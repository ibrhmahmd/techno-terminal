"""Manual retry of a FAILED notification log (#332)."""
import asyncio

from app.modules.notifications.schemas.notification_dto import NotificationLogDTO
from app.modules.notifications.repositories.notification_repository import NotificationRepository
from app.modules.notifications.services.base_notification_service import BaseNotificationService
from app.shared.exceptions import BusinessRuleError, NotFoundError


class NotificationRetryService(BaseNotificationService):
    async def retry_log(self, log_id: int) -> NotificationLogDTO:
        """Re-send the stored subject and body of a failed email, updating the same log row.

        Goes through the normal email dispatcher, so NOTIFICATION_ALLOWLIST applies.
        """
        # Committed before the send: the PENDING status also blocks a concurrent second retry.
        contact, body, subject = await asyncio.to_thread(self._begin_retry, log_id)
        success, error = await self._email.send(contact, body, subject)
        await asyncio.to_thread(self._update_log, log_id, success, error)
        return await asyncio.to_thread(self._read_log, log_id)

    def _begin_retry(self, log_id: int) -> tuple[str, str, str | None]:
        with self._new_session() as session:
            repo = NotificationRepository(session)
            # Row lock: a concurrent retry waits here, then sees PENDING and gets 409.
            log = repo.get_log(log_id, for_update=True)
            if log is None:
                raise NotFoundError(f"Notification log {log_id} not found.")
            if log.status != "FAILED":
                raise BusinessRuleError("Only failed notifications can be retried.")
            if log.channel != "EMAIL":
                raise BusinessRuleError("Only email notifications can be retried.")
            if log.report_period_start is not None:
                # Report emails carried a PDF attachment that the log does not store.
                raise BusinessRuleError("This notification cannot be retried (attachment).")
            repo.mark_log_retrying(log)
            session.commit()
            return log.recipient_contact, log.body, log.subject

    def _read_log(self, log_id: int) -> NotificationLogDTO:
        with self._new_session() as session:
            return NotificationLogDTO.model_validate(NotificationRepository(session).get_log(log_id))
