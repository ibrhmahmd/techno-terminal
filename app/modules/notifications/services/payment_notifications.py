"""
app/modules/notifications/services/payment_notifications.py
─────────────────────────────────────────────────────────────
Payment notification handlers.
"""
from app.db.uow import unit_of_work
import asyncio
from dataclasses import dataclass
from typing import Any, Optional
import logging
from fastapi import BackgroundTasks

from app.modules.notifications.repositories.reports_repository import ReportsRepository
from app.modules.notifications.services.base_notification_service import BaseNotificationService
from app.modules.notifications.repositories.notification_repository import NotificationRepository
from app.modules.finance.models.receipt import Receipt
from app.modules.finance.models.payment import Payment
from app.modules.crm.models.student_models import Student
from app.modules.academics.models.group_models import Group
from app.modules.enrollments.models.enrollment_models import Enrollment
from sqlmodel import select
from app.shared.exceptions import NotFoundError
from app.shared.datetime_utils import CAIRO_TZ, utc_now
from app.modules.auth.models.auth_models import User
from app.modules.hr.models.employee_models import Employee
from app.modules.finance import build_receipt_pdf
from app.modules.hr.models import Employee

logger = logging.getLogger(__name__)


@dataclass
class _ReceiptContext:
    """Everything _process_received needs, read in a thread with the session closed after."""
    template: Any
    recipients: Any
    receipt: Any
    payment_lines: Any
    student_name: Any
    group_name: Any
    instructor_name: Any
    actual_receipt_number: Any
    actual_receipt_id: Any
    payment_date: Any
    payment_time: Any
    payment_method: Any
    location: Any
    device: Any
    processed_by_name: Any
    processed_by_role: Any
    transaction_reference: Any
    balance_remaining: Any


class PaymentNotificationService(BaseNotificationService):
    """Handles: payment received, receipt."""
    
    def __init__(self, repo: NotificationRepository):
        super().__init__(repo)
    
    def notify_payment_received(
        self, receipt_id: int, student_id: int, amount: str,
        receipt_number: str, background_tasks: BackgroundTasks
    ) -> None:
        """Payment confirmation receipt. 404 before anything is queued if either id is unknown."""
        if not self._repo.entity_exists(Receipt, receipt_id):
            raise NotFoundError(f"Receipt {receipt_id} not found.")
        if not self._repo.entity_exists(Student, student_id):
            raise NotFoundError(f"Student {student_id} not found.")
        background_tasks.add_task(
            self._process_received, receipt_id, student_id, amount, receipt_number
        )
    
    # ── Private Processors ─────────────────────────────────────────────────
    
    def _load_receipt_context(self, receipt_id: int, student_id: int, receipt_number: str) -> Optional["_ReceiptContext"]:
        """Blocking DB reads. Returns None when nothing should be sent; the session is closed on return."""

        template = self._get_template_by_name("payment_receipt")
        if not template or not template.is_active:
            logger.warning(f"Payment receipt template not found or inactive for receipt {receipt_id}")
            return None

        # Get notification recipients with entity context for fallback alert
        recipients = self._resolve_notification_recipients(
            "payment_received",
            entity_id=receipt_id,
            entity_description=f"Receipt #{receipt_number}"
        )

        # Open a fresh session — the request session is already closed by the time
        # this background task executes.
        with unit_of_work(keep_loaded=True) as _uow:
            session = _uow.session
            # Fetch receipt
            receipt = session.get(Receipt, receipt_id)
            if not receipt:
                logger.error(f"Receipt {receipt_id} not found")
                return None

            # Fetch payment lines (receipt items)
            stmt = select(Payment).where(Payment.receipt_id == receipt_id)
            payment_lines = list(session.exec(stmt).all())

            # Get student info
            student = session.get(Student, student_id)
            student_name = student.full_name if student else f"Student #{student_id}"

            # Get group info from first payment line with enrollment
            group_name = "General Payment"
            instructor_name = "N/A"
            if payment_lines:
                first_payment = payment_lines[0]
                if first_payment.enrollment_id:
                    enrollment = session.get(Enrollment, first_payment.enrollment_id)
                    if enrollment:
                        group = session.get(Group, enrollment.group_id)
                        if group:
                            group_name = group.name
                            if group.instructor_id:
                                instructor = session.get(Employee, group.instructor_id)
                                if instructor:
                                    instructor_name = instructor.full_name

            # Build rich variables for subject and body - use receipt object's fields
            actual_receipt_number = receipt.receipt_number or f"REC-{receipt.id}"
            actual_receipt_id = receipt.id
            
            dt_obj = (receipt.paid_at or receipt.created_at or utc_now()).astimezone(CAIRO_TZ)
            payment_date = dt_obj.strftime("%Y-%m-%d")
            payment_time = dt_obj.strftime("%H:%M")

            # payment_method can be string or enum
            if receipt.payment_method:
                payment_method = receipt.payment_method.value if hasattr(receipt.payment_method, 'value') else str(receipt.payment_method)
            else:
                payment_method = "N/A"
                
            # Location and Device
            pm_lower = payment_method.lower()
            if pm_lower in ["card", "online", "stripe", "bank_transfer"]:
                location = "Online Portal"
                device = "Web Client"
            else:
                location = "KFS Branch"
                device = "Reception Desktop POS"
                
            transaction_reference = f"TXN-{actual_receipt_id}-{dt_obj.strftime('%M%S')}"
            
            # Fetch Processed By Info
            processed_by_name = "System Auto"
            processed_by_role = "System"
            if receipt.received_by:
                user = session.get(User, receipt.received_by)
                if user:
                    processed_by_name = user.username.split('@')[0] if user.username else f"User {user.id}"
                    processed_by_role = str(getattr(user, 'role', 'Admin'))
                    # Attempt to fetch Employee
                    stmt_emp = select(Employee).where(Employee.id == user.employee_id)
                    employee = session.exec(stmt_emp).first()
                    if employee:
                        processed_by_name = employee.full_name
                        processed_by_role = employee.job_title or processed_by_role

            # Fetch Remaining Balance
            balance_remaining = 0.0
            try:
                balance_remaining = ReportsRepository(session).get_student_remaining_debt(student.id)
            except Exception:
                pass

            return _ReceiptContext(
                template=template,
                recipients=recipients,
                receipt=receipt,
                payment_lines=payment_lines,
                student_name=student_name,
                group_name=group_name,
                instructor_name=instructor_name,
                actual_receipt_number=actual_receipt_number,
                actual_receipt_id=actual_receipt_id,
                payment_date=payment_date,
                payment_time=payment_time,
                payment_method=payment_method,
                location=location,
                device=device,
                processed_by_name=processed_by_name,
                processed_by_role=processed_by_role,
                transaction_reference=transaction_reference,
                balance_remaining=balance_remaining,
            )

    async def _process_received(self, receipt_id: int, student_id: int,
                                 amount: str, receipt_number: str) -> None:
        # Blocking DB reads and the reportlab render run in threads; the session is
        # closed before the PDF is built so no pool connection is held during it.
        ctx = await asyncio.to_thread(
            self._load_receipt_context, receipt_id, student_id, receipt_number
        )
        if ctx is None:
            return
        template = ctx.template
        recipients = ctx.recipients
        receipt = ctx.receipt
        payment_lines = ctx.payment_lines
        student_name = ctx.student_name
        group_name = ctx.group_name
        instructor_name = ctx.instructor_name
        actual_receipt_number = ctx.actual_receipt_number
        actual_receipt_id = ctx.actual_receipt_id
        payment_date = ctx.payment_date
        payment_time = ctx.payment_time
        payment_method = ctx.payment_method
        location = ctx.location
        device = ctx.device
        processed_by_name = ctx.processed_by_name
        processed_by_role = ctx.processed_by_role
        transaction_reference = ctx.transaction_reference
        balance_remaining = ctx.balance_remaining

        # Generate PDF attachment
        pdf_bytes = None
        try:
            pdf_bytes = await asyncio.to_thread(
                build_receipt_pdf,
                receipt=receipt,
                lines=payment_lines,
                total=float(amount),
                payer_name=student_name,
                currency="EGP",
                processed_by=f"{processed_by_name} ({processed_by_role})",
                location=location,
                device=device,
                transaction_ref=transaction_reference,
                balance_remaining=balance_remaining,
                payment_time=payment_time
            )
            logger.info(f"Generated receipt PDF for receipt {actual_receipt_number}")
        except Exception as e:
            logger.error(f"Failed to generate receipt PDF: {e}")

        variables = {
            "parent_name": "Admin",
            "student_name": student_name,
            "amount": amount,
            "receipt_number": actual_receipt_number,
            "receipt_id": str(actual_receipt_id),
            "group_name": group_name,
            "instructor_name": instructor_name,
            "payment_date": payment_date,
            "payment_time": payment_time,
            "payment_method": payment_method,
            "location": location,
            "device": device,
            "processed_by": processed_by_name,
            "processed_role": processed_by_role,
            "transaction_ref": transaction_reference,
            "balance_remaining": f"{balance_remaining:.2f}",
            "item_count": str(len(payment_lines)),
        }

        # Prepare attachments - use receipt.id as reliable fallback
        attachments = None
        if pdf_bytes:
            clean_student = "".join(c for c in student_name if c.isalnum() or c in " _-").replace(' ', '_')
            clean_group = "".join(c for c in group_name if c.isalnum() or c in " _-").replace(' ', '_')
            clean_time = payment_time.replace(':', '')
            filename = f"Receipt_{clean_student}_{clean_group}_{amount}EGP_{payment_date}_{clean_time}.pdf"
            attachments = [(filename, pdf_bytes, "application/pdf")]

        # Send to all enabled recipients with PDF attachment
        # (outside session context — dispatch uses its own I/O)
        for email, recipient_id, recipient_type in recipients:
            await self._dispatch(
                template, "EMAIL", recipient_type, recipient_id, email,
                variables, attachments=attachments
            )


