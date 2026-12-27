"""Smart Inbox request/response schemas with pagination and conversation threads."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class InboxMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email_account_id: int
    thread_id: Optional[int] = None
    provider_message_id: str
    provider_thread_id: str
    rfc_message_id: str = ""
    sender_name: str
    sender_email: str
    recipient_email: str
    subject: str
    snippet: str
    body_text: str
    body_html_sanitized: str
    received_at: datetime
    direction: str
    category: str
    priority_score: int
    ai_summary: str
    classification_reason: str
    security_flags: List[str]
    is_read: bool
    is_important: bool
    is_archived: bool
    is_demo: bool


class InboxListResponse(BaseModel):
    items: List[InboxMessageResponse]
    total: int
    page: int = 1
    page_size: int = 25
    total_pages: int = 1
    category_counts: dict[str, int]
    has_demo_data: bool


class ThreadConversationResponse(BaseModel):
    thread_id: int
    provider_thread_id: str
    subject: str
    messages: List[InboxMessageResponse]


class InboxUpdateRequest(BaseModel):
    is_read: Optional[bool] = None
    is_important: Optional[bool] = None
    is_archived: Optional[bool] = None


class InboxSyncRequest(BaseModel):
    email_account_id: Optional[int] = None
    max_results: int = Field(default=25, ge=1, le=100)
    page_token: Optional[str] = None
    query: Optional[str] = None


class InboxSyncResponse(BaseModel):
    synced_count: int
    duplicates_skipped: int
    classified_count: int
    account_email: str
    delivery_mode: str
    next_page_token: Optional[str] = None
    ai_classification_skipped: bool = False
    ai_warning: Optional[str] = None
    message: str


class InboxClassifyRequest(BaseModel):
    message_ids: Optional[List[int]] = None
    reclassify_all: bool = False
