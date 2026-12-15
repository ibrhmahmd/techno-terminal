"""
app/modules/notifications/services/bulk_notifications.py
─────────────────────────────────────────────────────────
Bulk marketing sends.
"""
from app.modules.notifications.services.base_notification_service import BaseNotificationService


class BulkNotificationService(BaseNotificationService):
    """Handles: bulk marketing sends."""

    # ── Bulk Marketing (now sends to all admins via email) ──────────────

    def send_bulk(
        self, parent_ids: list[int], template_name: str, extra_vars: dict, #TODO remove Dict and write a typed DTO class
        background_tasks
    ) -> int:
        """Queue email messages to all admins. Returns queued count."""
        template = self._get_template_by_name(template_name)
        if not template or not template.is_active:
            return 0
        
        # Get notification recipients (fallback handled automatically by base service)
        recipients = self._resolve_notification_recipients("bulk")
        
        count = 0
        for email, recipient_id, recipient_type in recipients:
            variables = extra_vars.copy()
            variables.setdefault("parent_name", "Admin")
            
            background_tasks.add_task(
                self._dispatch, template, "EMAIL", recipient_type,
                recipient_id, email, variables
            )
            count += 1
        

        return count
