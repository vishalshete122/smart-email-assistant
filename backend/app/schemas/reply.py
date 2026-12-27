"""AI Professional Reply Generator schemas."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field

ReplyTone = Literal["professional", "friendly", "formal", "concise", "detailed"]
ImproveAction = Literal["grammar", "rewrite", "shorten", "expand", "regenerate"]


class GenerateReplyRequest(BaseModel):
    inbox_message_id: Optional[int] = None
    recipient_email: Optional[EmailStr] = None
    original_subject: str = Field(default="", max_length=500)
    original_body: str = Field(default="", max_length=10000)
    user_hint: str = Field(..., min_length=2, max_length=2000)
    tone: ReplyTone = "professional"


class ImproveReplyRequest(BaseModel):
    draft_id: int
    action: ImproveAction
    tone: Optional[ReplyTone] = None
    extra_instruction: str = Field(default="", max_length=500)


class UpdateReplyDraftRequest(BaseModel):
    subject: str = Field(..., min_length=1, max_length=500)
    body: str = Field(..., min_length=2, max_length=15000)
    tone: Optional[ReplyTone] = None


class ApproveReplyRequest(BaseModel):
    draft_id: int


class SendReplyRequest(BaseModel):
    draft_id: int
    email_account_id: Optional[int] = None


class ReplyDraftResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    inbox_message_id: Optional[int] = None
    recipient_email: str
    original_subject: str
    original_body_excerpt: str
    user_hint: str
    tone: str
    subject: str
    body: str
    ai_provider_used: str
    status: str
    approved_by_user: bool
    approved_at: Optional[datetime] = None
    sent_at: Optional[datetime] = None
    provider_message_id: Optional[str] = None
    delivery_mode: str
    is_demo: bool
    created_at: datetime
    updated_at: datetime
