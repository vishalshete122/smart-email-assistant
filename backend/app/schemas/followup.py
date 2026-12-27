"""Follow-up agent request/response schemas."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class FollowUpCreateRequest(BaseModel):
    outreach_email_id: Optional[int] = None
    inbox_message_id: Optional[int] = None
    recipient_name: str = Field(default="", max_length=255)
    recipient_email: EmailStr
    company_name: str = Field(default="", max_length=255)
    original_subject: str = Field(..., min_length=1, max_length=500)
    interval_days: int = Field(default=3, ge=1, le=30)
    auto_send_permitted: bool = False


class FollowUpUpdateRequest(BaseModel):
    interval_days: Optional[int] = Field(default=None, ge=1, le=30)
    suggested_subject: Optional[str] = Field(default=None, max_length=500)
    suggested_body: Optional[str] = Field(default=None, max_length=15000)
    auto_send_permitted: Optional[bool] = None
    approve: Optional[bool] = None


class FollowUpResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    outreach_email_id: Optional[int] = None
    inbox_message_id: Optional[int] = None
    provider_thread_id: Optional[str] = None
    recipient_name: str
    recipient_email: str
    company_name: str
    original_subject: str
    interval_days: int
    attempt_number: int
    due_at: datetime
    suggested_subject: str
    suggested_body: str
    status: str
    auto_send_permitted: bool
    approved_by_user: bool
    approved_at: Optional[datetime] = None
    sent_at: Optional[datetime] = None
    cancellation_reason: str
    is_demo: bool
    is_overdue: bool = False
    created_at: datetime
    updated_at: datetime
