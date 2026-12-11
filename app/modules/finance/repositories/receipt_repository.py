"""
app/modules/finance/repositories/receipt_repository.py
─────────────────────────────────────────────────────
Concrete implementation of receipt repository.
"""
from datetime import date
from decimal import Decimal
from typing import Optional, List

from sqlalchemy import text
from sqlmodel import Session

from app.modules.finance.models import Receipt
from app.modules.finance.schemas import (
    ReceiptWithLinesDTO,
    CreateReceiptDTO,
    SearchReceiptsDTO,
)
from app.modules.finance.schemas import DailyReceiptItem, ReceiptSearchItem
from app.shared.datetime_utils import cairo_day_bounds, utc_now
from app.modules.finance.models import Payment

# A receipt's net total over its live payment rows (aliased p): payments and charges minus refunds.
_NET_TOTAL = (
    "COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type IN ('payment', 'charge')), 0)"
    " - COALESCE(SUM(p.amount) FILTER (WHERE p.transaction_type = 'refund'), 0)"
)


class ReceiptRepository:
    """Repository for receipt data access operations."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, dto: CreateReceiptDTO) -> Receipt:
        """Create a new receipt record."""
        receipt = Receipt(
            payer_name=dto.payer_name,
            payment_method=dto.payment_method,
            received_by=dto.received_by_user_id,
            notes=dto.notes,
            paid_at=utc_now(),
        )
        self._session.add(receipt)
        self._session.flush()
        return receipt

    def set_receipt_number(self, receipt_id: int) -> None:
        """Assign a formatted receipt number to an existing receipt."""
        stmt = text(
            """
            UPDATE receipts
            SET receipt_number = 'R-' || TO_CHAR(NOW() AT TIME ZONE 'UTC', 'YYYYMMDD') || '-' || id
            WHERE id = :rid
            """
        )
        self._session.execute(stmt, {"rid": receipt_id})
        # The raw UPDATE bypasses the ORM: reload so the loaded Receipt carries the number.
        receipt = self._session.get(Receipt, receipt_id)
        if receipt is not None:
            self._session.refresh(receipt)

    def get_by_id(self, receipt_id: int) -> Optional[Receipt]:
        """Get receipt by ID."""
        return self._session.get(Receipt, receipt_id)

    def get_with_lines(self, receipt_id: int) -> Optional[ReceiptWithLinesDTO]:
        """Get receipt with its payment lines."""

        receipt = self.get_by_id(receipt_id)
        if not receipt:
            return None

        payments = (
            self._session.query(Payment)
            .where(Payment.receipt_id == receipt_id, Payment.deleted_at.is_(None))
            .all()
        )

        return ReceiptWithLinesDTO(receipt=receipt, lines=list(payments))

    def get_total(self, receipt_id: int) -> Decimal:
        """Calculate total amount for a receipt (payments - refunds)."""
        stmt = text(
            f"""
            SELECT {_NET_TOTAL} AS total
            FROM payments p
            WHERE p.receipt_id = :rid AND p.deleted_at IS NULL
            """
        )
        result = self._session.execute(stmt, {"rid": receipt_id}).scalar()
        return Decimal(str(result or 0))

    def list_by_date(
        self, target_date: date, limit: int = 1000
    ) -> List[DailyReceiptItem]:
        """List receipts issued on a specific date."""
        fd_start, td_end = cairo_day_bounds(target_date)

        stmt = text(
            f"""
            SELECT 
                r.id as receipt_id,
                r.receipt_number,
                r.payer_name,
                {_NET_TOTAL} AS total,
                r.payment_method,
                COALESCE(r.paid_at, r.created_at) as issued_at
            FROM receipts r
            LEFT JOIN payments p ON p.receipt_id = r.id AND p.deleted_at IS NULL
            WHERE COALESCE(r.paid_at, r.created_at) >= :fd_start AND COALESCE(r.paid_at, r.created_at) < :td_end
            GROUP BY r.id, r.receipt_number, r.payer_name, r.payment_method, COALESCE(r.paid_at, r.created_at)
            ORDER BY issued_at DESC
            LIMIT :limit
            """
        )
        rows = self._session.execute(
            stmt, {"fd_start": fd_start, "td_end": td_end, "limit": limit}
        ).all()

        return [
            DailyReceiptItem(
                receipt_id=row.receipt_id,
                receipt_number=row.receipt_number or "PENDING",
                payer_name=row.payer_name,
                total_amount=float(row.total or 0),
                payment_method=row.payment_method or "unknown",
                issued_at=row.issued_at,
            )
            for row in rows
        ]

    def search(self, criteria: SearchReceiptsDTO) -> List[ReceiptSearchItem]:
        """Search receipts with filters."""
        fd_start = cairo_day_bounds(criteria.from_date)[0]
        td_end = cairo_day_bounds(criteria.to_date)[1]
        where_clauses = ["COALESCE(r.paid_at, r.created_at) >= :fd_start AND COALESCE(r.paid_at, r.created_at) < :td_end"]
        params: dict = {"fd_start": fd_start, "td_end": td_end, "limit": criteria.limit}

        if criteria.payer_name_contains:
            where_clauses.append("r.payer_name ILIKE :pnam")
            params["pnam"] = f"%{criteria.payer_name_contains.strip()}%"

        if criteria.student_id is not None:
            where_clauses.append(
                "EXISTS (SELECT 1 FROM payments pstu WHERE pstu.receipt_id = r.id AND pstu.student_id = :sid)"
            )
            params["sid"] = criteria.student_id

        pat = (criteria.receipt_number_contains or "").strip()
        if pat:
            where_clauses.append("r.receipt_number ILIKE :rpat")
            params["rpat"] = f"%{pat}%"

        where_sql = " AND ".join(where_clauses)
        stmt = text(f"""
            SELECT
                r.id,
                r.receipt_number,
                r.payer_name,
                r.payment_method,
                COALESCE(r.paid_at, r.created_at) as paid_at,
                (SELECT {_NET_TOTAL} FROM payments p WHERE p.receipt_id = r.id AND p.deleted_at IS NULL) AS total
            FROM receipts r
            WHERE {where_sql}
            ORDER BY paid_at DESC
            LIMIT :limit
        """)
        rows = self._session.execute(stmt, params).all()

        return [
            ReceiptSearchItem(
                id=row.id,
                receipt_number=row.receipt_number,
                payer_name=row.payer_name,
                payment_method=row.payment_method or "unknown",
                paid_at=row.paid_at,
                total_amount=float(row.total or 0),
            )
            for row in rows
        ]
