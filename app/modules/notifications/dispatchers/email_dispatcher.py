"""
app/modules/notifications/dispatchers/email_dispatcher.py
────────────────────────────────────────────────────────
Gmail SMTP email dispatcher — implements IMessageDispatcher.

Uses Python stdlib smtplib (zero dependencies).
Architecture is abstract — swap for SendGrid/Resend by replacing this file only.
"""
import asyncio
import logging
import smtplib
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email import encoders
from typing import List, Optional, Tuple

import logfire

from app.core.config import settings
from app.modules.notifications.dispatchers.allowlist import is_contact_allowed
from app.modules.notifications.dispatchers.i_dispatcher import IMessageDispatcher
import os

logger = logging.getLogger(__name__)


class GmailEmailDispatcher(IMessageDispatcher):
    """
    Sends emails via Gmail SMTP using App Password auth.

    Configuration via env vars:
        GMAIL_SENDER_ADDRESS
        GMAIL_APP_PASSWORD
    """

    SMTP_HOST = "smtp.gmail.com"
    SMTP_PORT = 465
    SMTP_TIMEOUT_SECONDS = 30

    async def send(
        self,
        recipient: str,
        body: str,
        subject: Optional[str] = None,
        attachments: Optional[List[Tuple[str, bytes, str]]] = None,
    ) -> Tuple[bool, Optional[str]]:
        """
        Send an HTML email with optional attachments.

        Args:
            recipient: Email address.
            body: HTML email body.
            subject: Email subject line.
            attachments: List of (filename, file_bytes, mimetype) tuples.

        Returns:
            (True, None) on success, (False, error_message) on failure.
        """
        if "TESTING" in os.environ or "PYTEST_CURRENT_TEST" in os.environ:
            original_recipient = recipient
            recipient = settings.fallback_email
            subject = f"[TEST] {subject or 'Techno Kids Notification'} (Intended: {original_recipient})"

        if not is_contact_allowed(recipient):
            logger.info("Email suppressed by NOTIFICATION_ALLOWLIST: %s", recipient)
            logfire.info("notification_suppressed", channel="EMAIL", recipient=recipient)
            return False, "suppressed: recipient not in NOTIFICATION_ALLOWLIST"

        try:
            # Create message container
            msg = MIMEMultipart("mixed")
            msg["Subject"] = subject or "Techno Kids Notification"
            msg["From"] = settings.gmail_sender_address
            msg["To"] = recipient

            # Attach HTML body
            msg.attach(MIMEText(body, "html"))

            # Attach files if provided
            if attachments:
                for filename, file_bytes, mimetype in attachments:
                    maintype, subtype = mimetype.split("/", 1) if "/" in mimetype else (mimetype, "application")
                    part = MIMEBase(maintype, subtype)
                    part.set_payload(file_bytes)
                    encoders.encode_base64(part)
                    part.add_header(
                        "Content-Disposition",
                        f"attachment; filename=\"{filename}\"",
                    )
                    msg.attach(part)

            # Run blocking SMTP operations in thread pool
            def _send_email():
                with smtplib.SMTP_SSL(
                    self.SMTP_HOST, self.SMTP_PORT, timeout=self.SMTP_TIMEOUT_SECONDS
                ) as server:
                    server.login(
                        settings.gmail_sender_address,
                        settings.gmail_app_password,
                    )
                    server.sendmail(
                        settings.gmail_sender_address,
                        recipient,
                        msg.as_string(),
                    )

            await asyncio.to_thread(_send_email)

            logger.info("Email sent to %s — subject: %s", recipient, subject)
            return True, None

        except smtplib.SMTPAuthenticationError as e:
            error_msg = f"SMTP auth failed: {e}"
            logger.error(error_msg)
            logfire.error("smtp_auth_failed", recipient=recipient, error=error_msg)
            return False, error_msg

        except Exception as e:
            error_msg = f"Email send error: {type(e).__name__}: {e}"
            logger.error(error_msg)
            return False, error_msg
