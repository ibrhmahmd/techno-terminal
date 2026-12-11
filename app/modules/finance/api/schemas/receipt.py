"""
app/api/schemas/finance/receipt.py
────────────────────────────────────
Public-facing Receipt DTOs.
"""
from datetime import datetime
from typing import Literal, Optional, TypeAlias

from pydantic import BaseModel, field_validator

from app.shared.constants import PaymentMethod, PaymentType, PAYMENT_METHOD_MAP
from app.modules.finance.schemas import ReceiptLineInput
from app.modules.finance.schemas.receipt_generation import BatchGenerateResponse, BatchReceiptItem  # noqa: F401


class ReceiptCreationResponse(BaseModel):
    """
    Response returned when a new receipt is created.
    """
    receipt_id: int
    receipt_number: Optional[str] = None
    payment_method: str
    paid_at: Optional[datetime] = None
    lines: int
    total: float
    payment_ids: list[int]


class ReceiptLineResponse(BaseModel):
    id: int
    student_id: int
    enrollment_id: Optional[int] = None
    amount: float
    transaction_type: str
    payment_type: str
    discount: float = 0.0
    notes: Optional[str] = None

    model_config = {"from_attributes": True}


class ReceiptHeaderResponse(BaseModel):
    id: int
    receipt_number: Optional[str] = None
    payer_name: Optional[str] = None
    payment_method: str
    paid_at: Optional[datetime] = None
    notes: Optional[str] = None

    model_config = {"from_attributes": True}


class ReceiptDetailResponse(BaseModel):
    """
    Full detail including lines.
    """
    receipt: ReceiptHeaderResponse
    lines: list[ReceiptLineResponse]
    total: float


class ReceiptListItem(BaseModel):
    """
    Slim receipt for search endpoints.
    """
    id: int
    receipt_number: Optional[str] = None
    payer_name: Optional[str] = None
    payment_method: str
    paid_at: Optional[datetime] = None
    total_amount: float = 0.0  # net: payments and charges minus refunds

    model_config = {"from_attributes": True}


class RefundResponse(BaseModel):
    """
    Result of issuing a refund.
    """
    receipt_number: Optional[str] = None
    refunded_amount: float
    new_balance: Optional[float] = None


class ReceiptLineRequest(BaseModel):
    """Line item for receipt creation requests."""
    student_id: int
    enrollment_id: Optional[int] = None
    amount: float
    payment_type: PaymentType = "course_level"


class CreateReceiptRequest(BaseModel):
    payer_name: Optional[str] = None
    method: PaymentMethod = "cash"
    notes: Optional[str] = None
    allow_credit: bool = True
    lines: list[ReceiptLineInput]

    @field_validator("method", mode="before")
    @classmethod
    def normalize_payment_method(cls, v: str) -> str:
        """
        Normalize any frontend payment method format to canonical backend value.

        Accepts icon names ("bolt"), display labels ("instaPay"), lowercase
        labels, or coded values. If the value is in PAYMENT_METHOD_MAP,
        return the canonical form. If not, return as-is so Pydantic's Literal
        validation produces a clean 422 error.
        """
        if not isinstance(v, str):
            return v
        canonical = PAYMENT_METHOD_MAP.get(v.lower())
        return canonical if canonical is not None else v

    @field_validator("lines")
    @classmethod
    def reject_competition_lines(cls, v: list[ReceiptLineInput]) -> list[ReceiptLineInput]:
        """Competition fees must go through the team-member pay endpoint (#242)."""
        if any(line.payment_type == "competition" for line in v):
            raise ValueError(
                "Competition fee lines are not accepted here; "
                "use the competition fee payment endpoint (POST /teams/{team_id}/members/{student_id}/pay)."
            )
        return v


class IssueRefundRequest(BaseModel):
    payment_id: int
    amount: float
    reason: str
    method: str = "cash"


ReceiptTemplate: TypeAlias = Literal["standard", "detailed"]


class MarkReceiptSentRequest(BaseModel):
    """Request to mark a receipt as sent."""
    pass


class BatchGenerateRequest(BaseModel):
    """Request for batch receipt generation."""
    receipt_ids: list[int]
    template_name: ReceiptTemplate = "standard"


class ReceiptGenerationResponse(BaseModel):
    """Response for single receipt generation."""
    receipt_id: int
    content: str
    content_type: str = "text/plain"
    template_name: ReceiptTemplate
    include_balance: bool
    generated_at: datetime
