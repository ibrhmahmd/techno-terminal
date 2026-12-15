from datetime import date
from typing import Literal

from pydantic import BaseModel


class ReportDeliveryResult(BaseModel):
    report_type: str
    period_start: date
    outcome: Literal[
        "delivered",
        "partial",
        "failed",
        "nothing_to_send",
        "disabled",
        "not_configured",
    ]
    sent: int = 0
    failed: int = 0
    skipped: int = 0
    errors: list[str] = []
