"""Company discovery, contact verification, and AI cold outreach routes."""

from typing import List

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.outreach import (
    CampaignResponse,
    CompanyWithContactsResponse,
    ContactImportRequest,
    ContactResponse,
    DiscoverCompaniesRequest,
    GenerateOutreachRequest,
    InspectWebsiteRequest,
    OptOutRequest,
    OutreachApprovalRequest,
    OutreachEmailResponse,
    OutreachEmailUpdateRequest,
    OutreachSendRequest,
    SuppressedRecipientResponse,
)
from app.services.outreach_service import (
    add_suppressed_recipient,
    approve_or_reject_outreach,
    discover_companies,
    generate_outreach_email,
    import_user_contacts,
    inspect_company_website,
    list_campaigns,
    list_discovered_companies,
    list_suppressed_recipients,
    send_outreach_email,
    update_outreach_email,
    verify_contact,
)

router = APIRouter(prefix="/outreach", tags=["AI Outreach & Discovery"])


@router.post("/discover", response_model=List[CompanyWithContactsResponse])
def discover(
    payload: DiscoverCompaniesRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return discover_companies(db, current_user, payload)


@router.get("/companies", response_model=List[CompanyWithContactsResponse])
def get_companies(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_discovered_companies(db, current_user)


@router.post("/companies/inspect-website", response_model=CompanyWithContactsResponse, status_code=status.HTTP_201_CREATED)
def inspect_website(
    payload: InspectWebsiteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return inspect_company_website(db, current_user, payload)


@router.post("/contacts/import", response_model=List[CompanyWithContactsResponse], status_code=status.HTTP_201_CREATED)
def import_contacts(
    payload: ContactImportRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return import_user_contacts(db, current_user, payload)


@router.post("/contacts/{contact_id}/verify", response_model=ContactResponse)
def verify_single_contact(
    contact_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return verify_contact(db, current_user, contact_id)


@router.post("/generate", response_model=OutreachEmailResponse, status_code=status.HTTP_201_CREATED)
def generate_outreach(
    payload: GenerateOutreachRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return generate_outreach_email(db, current_user, payload)


@router.get("/campaigns", response_model=List[CampaignResponse])
def get_campaigns(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_campaigns(db, current_user)


@router.put("/emails/{email_id}", response_model=OutreachEmailResponse)
def edit_outreach_email(
    email_id: int,
    payload: OutreachEmailUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return update_outreach_email(db, current_user, email_id, payload)


@router.post("/approve", response_model=OutreachEmailResponse)
def approve_outreach(
    payload: OutreachApprovalRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return approve_or_reject_outreach(db, current_user, payload)


@router.post("/send", response_model=OutreachEmailResponse)
def send_outreach(
    payload: OutreachSendRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return send_outreach_email(db, current_user, payload)


@router.post("/opt-out", response_model=SuppressedRecipientResponse, status_code=status.HTTP_201_CREATED)
def register_opt_out(
    payload: OptOutRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return add_suppressed_recipient(db, current_user, payload)


@router.get("/suppressed", response_model=List[SuppressedRecipientResponse])
def get_suppressed_list(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_suppressed_recipients(db, current_user)
