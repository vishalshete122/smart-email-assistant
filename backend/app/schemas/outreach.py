"""Company discovery, contact verification, campaign, and cold outreach schemas."""

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field

OutreachObjective = Literal[
    "job_opportunity",
    "internship",
    "freelance_project",
    "client_acquisition",
    "business_collaboration",
]


class DiscoverCompaniesRequest(BaseModel):
    objective: OutreachObjective = "job_opportunity"
    industry: str = Field(default="", max_length=120)
    company_type: str = Field(default="", max_length=100)
    location: str = Field(default="", max_length=120)
    role: str = Field(default="", max_length=120)
    include_sample_directory: bool = False


class InspectWebsiteRequest(BaseModel):
    website_url: str = Field(..., min_length=4, max_length=500)
    company_name: str = Field(default="", max_length=255)


class ContactImportItem(BaseModel):
    company_name: str = Field(..., min_length=1, max_length=255)
    industry: str = Field(default="", max_length=120)
    company_type: str = Field(default="", max_length=100)
    location: str = Field(default="", max_length=120)
    website: str = Field(default="", max_length=500)
    opportunity_context: str = Field(default="", max_length=1000)
    contact_name: Optional[str] = Field(default=None, max_length=255)
    role: str = Field(default="", max_length=150)
    email: Optional[str] = Field(default=None, max_length=255)
    source_url: str = Field(default="", max_length=500)


class ContactImportRequest(BaseModel):
    items: List[ContactImportItem] = Field(..., min_length=1, max_length=100)


class ContactResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    company_name: str = ""
    company_industry: str = ""
    company_website: str = ""
    company_location: str = ""
    full_name: Optional[str] = None
    role: str
    email: Optional[str] = None
    source_url: str
    source_type: str
    verification_status: str
    verification_notes: str
    opted_out: bool
    is_sample_data: bool
    created_at: datetime


class CompanyWithContactsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    industry: str
    company_type: str
    location: str
    website: str
    description: str
    opportunity_context: str
    source_name: str
    source_url: str
    is_sample_data: bool
    contacts: List[ContactResponse] = Field(default_factory=list)


class GenerateOutreachRequest(BaseModel):
    campaign_id: Optional[int] = None
    campaign_name: Optional[str] = Field(default=None, max_length=255)
    objective: OutreachObjective = "job_opportunity"
    contact_id: Optional[int] = None
    company_name: Optional[str] = Field(default=None, max_length=255)
    company_industry: str = Field(default="", max_length=120)
    company_website: str = Field(default="", max_length=500)
    opportunity_context: str = Field(default="", max_length=1500)
    recipient_name: str = Field(default="", max_length=255)
    recipient_role: str = Field(default="", max_length=150)
    recipient_email: Optional[EmailStr] = None
    tone: Literal["professional", "friendly", "formal", "concise", "detailed"] = "professional"
    custom_notes: str = Field(default="", max_length=1000)


class OutreachEmailUpdateRequest(BaseModel):
    subject: str = Field(..., min_length=2, max_length=500)
    body: str = Field(..., min_length=10, max_length=15000)


class OutreachApprovalRequest(BaseModel):
    outreach_email_id: int
    action: Literal["approve", "reject"] = "approve"


class OutreachSendRequest(BaseModel):
    outreach_email_id: int
    email_account_id: Optional[int] = None
    create_followup: bool = True
    followup_interval_days: int = Field(default=3, ge=1, le=30)


class OptOutRequest(BaseModel):
    email: EmailStr
    reason: Literal["opt_out", "bounce", "manual"] = "opt_out"
    notes: str = Field(default="", max_length=500)


class SuppressedRecipientResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    reason: str
    notes: str
    created_at: datetime


class OutreachEmailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    campaign_id: int
    company_id: Optional[int] = None
    contact_id: Optional[int] = None
    recipient_name: str
    recipient_email: str
    company_name: str
    subject: str
    body: str
    personalization_notes: str
    ai_provider_used: str
    status: str
    approved_by_user: bool
    approved_at: Optional[datetime] = None
    sent_at: Optional[datetime] = None
    provider_message_id: Optional[str] = None
    provider_thread_id: Optional[str] = None
    delivery_mode: str
    is_demo: bool
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class CampaignResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    objective: str
    target_industry: str
    target_location: str
    target_role: str
    status: str
    created_at: datetime
    emails: List[OutreachEmailResponse] = Field(default_factory=list)
