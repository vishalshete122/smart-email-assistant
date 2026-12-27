"""Connected email account schemas (tokens are intentionally excluded)."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class EmailAccountResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    provider: str
    email_address: str
    display_name: str
    is_mock: bool
    is_active: bool
    scopes: str
    has_send_scope: bool = False
    last_synced_at: Optional[datetime] = None
    created_at: datetime


class MockAccountConnectRequest(BaseModel):
    email_address: EmailStr = "dev.tester@demo.example.com"
    display_name: str = Field(default="Developer Test Mailbox", max_length=120)
    seed_sample_emails: bool = True


class GmailAuthUrlResponse(BaseModel):
    configured: bool
    auth_url: Optional[str] = None
    scopes: list[str]
    redirect_uri: str
    message: str


class ProviderCapabilitiesResponse(BaseModel):
    gmail_oauth_configured: bool
    google_redirect_uri: str
    microsoft_graph_configured: bool
    microsoft_graph_status: str
    mock_mode_available: bool
    recommended_gmail_scopes: list[str]
