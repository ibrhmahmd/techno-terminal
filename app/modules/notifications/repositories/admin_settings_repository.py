"""
app/modules/notifications/repositories/admin_settings_repository.py
─────────────────────────────────────────────────────────────────
Repository for admin notification settings and additional recipients.
"""
from typing import Optional, List

from sqlalchemy import text
from sqlmodel import Session



class AdminSettingsRepository:
    """Data access for admin notification settings."""

    def __init__(self, session: Session) -> None:
        self._session = session

    # ── Admin Notification Settings ─────────────────────────────────────

    def get_admin_settings(self, admin_id: int) -> List[dict]:
        """Get all notification settings for an admin."""
        result = self._session.exec(
            text("""SELECT notification_type, is_enabled, channel 
                FROM admin_notification_settings 
                WHERE admin_id = :admin_id"""),
            params={"admin_id": admin_id}
        ).all()
        return [
            {"notification_type": r[0], "is_enabled": r[1], "channel": r[2]}
            for r in result
        ]

    def get_setting(self, admin_id: int, notification_type: str) -> Optional[dict]:
        """Get specific setting for an admin."""
        result = self._session.exec(
            text("""SELECT notification_type, is_enabled, channel 
                FROM admin_notification_settings 
                WHERE admin_id = :admin_id AND notification_type = :notification_type"""),
            params={"admin_id": admin_id, "notification_type": notification_type}
        ).first()
        if result:
            return {"notification_type": result[0], "is_enabled": result[1], "channel": result[2]}
        return None

    def upsert_setting(
        self, admin_id: int, notification_type: str, is_enabled: bool, channel: str = "EMAIL"
    ) -> None:
        """Create or update a setting."""
        existing = self.get_setting(admin_id, notification_type)
        if existing:
            self._session.exec(
                text("""UPDATE admin_notification_settings 
                    SET is_enabled = :is_enabled, channel = :channel, updated_at = NOW()
                    WHERE admin_id = :admin_id AND notification_type = :notification_type"""),
                params={"admin_id": admin_id, "notification_type": notification_type, "is_enabled": is_enabled, "channel": channel}
            )
        else:
            self._session.exec(
                text("""INSERT INTO admin_notification_settings 
                    (admin_id, notification_type, is_enabled, channel)
                    VALUES (:admin_id, :notification_type, :is_enabled, :channel)"""),
                params={"admin_id": admin_id, "notification_type": notification_type, "is_enabled": is_enabled, "channel": channel}
            )
        self._session.commit()

    def initialize_default_settings(self, admin_id: int) -> None:
        """Create default settings for a new admin (all enabled)."""
        notification_types = [
            "enrollment_created", "enrollment_dropped",
            "enrollment_transferred",
            "payment_received",
            "daily_report", "weekly_report", "monthly_report",
            "competition_team_registration", "competition_fee_payment", "competition_placement",
            "admin_login_alert"
        ]
        for notif_type in notification_types:
            existing = self.get_setting(admin_id, notif_type)
            if not existing:
                self.upsert_setting(admin_id, notif_type, True, "EMAIL")

    # ── Additional Recipients ────────────────────────────────────────────

    def get_additional_recipients(self, admin_id: int = None) -> List[dict]:
        """Get all additional recipients (global - ignores admin_id)."""
        result = self._session.exec(
            text("""SELECT id, email, label, notification_types, is_active
                FROM notification_additional_recipients""")
        ).all()
        return [
            {
                "id": r[0], "email": r[1], "label": r[2],
                "notification_types": r[3], "is_active": r[4]
            }
            for r in result
        ]

    def get_recipient(self, recipient_id: int) -> Optional[dict]:
        """Get specific recipient."""
        result = self._session.exec(
            text("""SELECT id, email, label, notification_types, is_active
                FROM notification_additional_recipients
                WHERE id = :recipient_id"""),
            params={"recipient_id": recipient_id}
        ).first()
        if result:
            return {
                "id": result[0], "email": result[1], "label": result[2],
                "notification_types": result[3], "is_active": result[4]
            }
        return None

    def add_recipient(
        self, admin_id: int, email: str, label: Optional[str] = None,
        notification_types: Optional[List[str]] = None
    ) -> int:
        """Add new recipient. Returns recipient ID."""
        result = self._session.exec(
            text("""INSERT INTO notification_additional_recipients 
                (admin_id, email, label, notification_types)
                VALUES (:admin_id, :email, :label, :notification_types)
                RETURNING id"""),
            params={
                "admin_id": admin_id,
                "email": email,
                "label": label,
                "notification_types": notification_types,
            }
        ).first()
        self._session.commit()
        return result[0] if result else 0

    def update_recipient(
        self, recipient_id: int, email: Optional[str] = None,
        label: Optional[str] = None, notification_types: Optional[List[str]] = None,
        is_active: Optional[bool] = None
    ) -> bool:
        """Update recipient. Returns True if found."""
        set_clauses = []
        params = {"recipient_id": recipient_id}
        if email is not None:
            set_clauses.append("email = :email")
            params["email"] = email
        if label is not None:
            set_clauses.append("label = :label")
            params["label"] = label
        if notification_types is not None:
            set_clauses.append("notification_types = :notification_types")
            params["notification_types"] = notification_types
        if is_active is not None:
            set_clauses.append("is_active = :is_active")
            params["is_active"] = is_active

        if not set_clauses:
            return False

        set_clauses.append("updated_at = NOW()")

        self._session.exec(
            text(f"""UPDATE notification_additional_recipients
                SET {', '.join(set_clauses)}
                WHERE id = :recipient_id"""),
            params=params
        )
        self._session.commit()
        return True

    def delete_recipient(self, recipient_id: int) -> bool:
        """Delete recipient. Returns True if found."""
        result = self._session.exec(
            text("DELETE FROM notification_additional_recipients WHERE id = :recipient_id"),
            params={"recipient_id": recipient_id}
        )
        self._session.commit()
        return result.rowcount > 0

    def get_enabled_additional_recipients(self, notification_type: str) -> list[tuple[int, str]]:
        """(id, email) of active additional recipients subscribed to a notification type
        whose admin has that type enabled."""
        result = self._session.execute(
            text("""
                SELECT nar.id, nar.email
                FROM notification_additional_recipients nar
                JOIN admin_notification_settings ans
                    ON ans.admin_id = nar.admin_id
                    AND ans.notification_type = :notification_type
                    AND ans.is_enabled = true
                WHERE nar.is_active = true
                AND (nar.notification_types IS NULL OR :notification_type = ANY(nar.notification_types))
            """),
            {"notification_type": notification_type},
        ).all()
        return [(row[0], row[1]) for row in result]

    def is_notification_type_disabled(self, notification_type: str) -> bool:
        """True when an admin has an explicit setting row disabling this type."""
        check = self._session.execute(
            text("SELECT 1 FROM admin_notification_settings WHERE notification_type = :t AND is_enabled = false"),
            {"t": notification_type},
        ).first()
        return check is not None
