"""Dashboard stats, analytics, and audit log schemas (real account statistics)."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict


class ActivityPoint(BaseModel):
    date: str
    sent: int
    replies: int
    followups: int


class CategoryBreakdown(BaseModel):
    category: str
    count: int


class RecentActivityItem(BaseModel):
    id: str
    type: str  # outreach | reply | inbox | followup
    title: str
    subtitle: str
    status: str
    timestamp: datetime
    is_demo: bool


class ConnectedAccountSummary(BaseModel):
    id: int
    provider: str
    email_address: str
    is_mock: bool
    is_active: bool
    has_send_scope: bool = False
    last_synced_at: datetime | None = None


class DashboardStatsResponse(BaseModel):
    total_emails_sent: int
    real_emails_sent: int
    demo_emails_sent: int
    total_replies_received: int
    pending_followups: int
    overdue_followups: int
    important_inbox_emails: int
    suspicious_inbox_emails: int
    outreach_response_rate_pct: float = 0.0
    daily_send_used: int
    daily_send_limit: int
    contains_demo_data: bool
    excluded_demo_records: int = 0
    ai_mode: str
    ai_model: Optional[str] = None
    ai_status_message: str = ""
    email_mode: str
    gmail_sync_status: str = "not_connected"
    allow_mock_mode: bool = False
    outreach_activity: List[ActivityPoint]
    inbox_categories: List[CategoryBreakdown]
    recent_activity: List[RecentActivityItem]
    connected_accounts: List[ConnectedAccountSummary]


class AnalyticsResponse(BaseModel):
    contains_demo_data: bool
    excluded_demo_records: int = 0
    outreach_funnel: List[Dict[str, Any]]
    inbox_distribution: List[CategoryBreakdown]
    followup_breakdown: List[Dict[str, Any]]
    daily_activity: List[ActivityPoint]
    response_rate_pct: float
    approval_rate_pct: float


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    action: str
    resource_type: str
    resource_id: str | None = None
    status: str
    details: Dict[str, Any]
    created_at: datetime
