from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict


class NotificationLogDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    template_id: Optional[int]
    channel: str
    recipient_type: str
    recipient_id: int
    recipient_contact: str
    subject: Optional[str]
    body: str
    status: str
    error_message: Optional[str]
    sent_at: Optional[datetime]
    created_at: datetime
    retry_count: Optional[int] = None


class BulkSendResultDTO(BaseModel):
    queued_count: int
