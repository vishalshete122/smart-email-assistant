"""AI Cold Email Outreach, Real Public Company Discovery, Contact Verification, and Approval-Gated Sending."""

from datetime import datetime, timedelta, timezone
from typing import List

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.audit import log_audit_event
from app.core.config import get_settings
from app.database.session import safe_commit
from app.integrations.ai_provider import get_ai_provider
from app.integrations.discovery_sources import (
    DiscoveredLead,
    discover_public_companies,
    evaluate_contact_verification,
    inspect_public_company_website,
    search_sample_directory,
)
from app.integrations.email_provider import EmailProviderPermissionError, get_email_provider
from app.models.campaign import Campaign, OutreachEmail
from app.models.company import Company, Contact, SuppressedRecipient
from app.models.followup import FollowUp
from app.models.user import User, UserProfile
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
from app.services.email_account_service import (
    ensure_send_permission,
    get_active_account,
    get_valid_access_token,
)
from app.services.followup_service import check_replies_and_update_status
from app.utils.sanitize import is_valid_email_format


def _serialize_contact(contact: Contact, company: Company) -> ContactResponse:
    return ContactResponse(
        id=contact.id,
        company_id=company.id,
        company_name=company.name,
        company_industry=company.industry,
        company_website=company.website,
        company_location=company.location,
        full_name=contact.full_name,
        role=contact.role,
        email=contact.email,
        source_url=contact.source_url,
        source_type=contact.source_type,
        verification_status=contact.verification_status,
        verification_notes=contact.verification_notes,
        opted_out=contact.opted_out,
        is_sample_data=contact.is_sample_data,
        created_at=contact.created_at,
    )


def _serialize_company(company: Company) -> CompanyWithContactsResponse:
    return CompanyWithContactsResponse(
        id=company.id,
        name=company.name,
        industry=company.industry,
        company_type=company.company_type,
        location=company.location,
        website=company.website,
        description=company.description,
        opportunity_context=company.opportunity_context,
        source_name=company.source_name,
        source_url=company.source_url,
        is_sample_data=company.is_sample_data,
        contacts=[_serialize_contact(c, company) for c in company.contacts],
    )


def _persist_leads(db: Session, user: User, leads: List[DiscoveredLead]) -> List[Company]:
    suppressed_emails = {
        s.email.lower()
        for s in db.query(SuppressedRecipient).filter(SuppressedRecipient.user_id == user.id).all()
    }
    companies_out: List[Company] = []
    for lead in leads:
        company = (
            db.query(Company)
            .filter(Company.user_id == user.id, Company.name == lead.company_name)
            .first()
        )
        if not company:
            company = Company(
                user_id=user.id,
                name=lead.company_name,
                industry=lead.industry,
                company_type=lead.company_type,
                location=lead.location,
                website=lead.website,
                description=lead.description,
                opportunity_context=lead.opportunity_context,
                source_name=lead.source_name,
                source_url=lead.source_url,
                is_sample_data=lead.is_sample_data,
            )
            db.add(company)
            db.flush()

            is_opted_out = bool(lead.email and lead.email.lower() in suppressed_emails)
            status_str, notes = evaluate_contact_verification(
                email=lead.email,
                website=lead.website,
                source_type=lead.source_type,
                opted_out=is_opted_out,
            )
            contact = Contact(
                user_id=user.id,
                company_id=company.id,
                full_name=lead.contact_name,
                role=lead.role,
                email=lead.email.lower() if lead.email else None,
                source_url=lead.source_url,
                source_type=lead.source_type,
                verification_status=status_str,
                verification_notes=lead.verification_notes or notes,
                opted_out=is_opted_out,
                is_sample_data=lead.is_sample_data,
            )
            db.add(contact)
            db.flush()
        elif lead.email and not any(c.email == lead.email.lower() for c in company.contacts):
            is_opted_out = lead.email.lower() in suppressed_emails
            status_str, notes = evaluate_contact_verification(
                email=lead.email,
                website=lead.website or company.website,
                source_type=lead.source_type,
                opted_out=is_opted_out,
            )
            db.add(
                Contact(
                    user_id=user.id,
                    company_id=company.id,
                    full_name=lead.contact_name,
                    role=lead.role,
                    email=lead.email.lower(),
                    source_url=lead.source_url,
                    source_type=lead.source_type,
                    verification_status=status_str,
                    verification_notes=lead.verification_notes or notes,
                    opted_out=is_opted_out,
                    is_sample_data=lead.is_sample_data,
                )
            )
            db.flush()
        companies_out.append(company)

    db.commit()
    for comp in companies_out:
        db.refresh(comp)
    return companies_out


def discover_companies(
    db: Session, user: User, payload: DiscoverCompaniesRequest
) -> List[CompanyWithContactsResponse]:
    settings = get_settings()
    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()

    if payload.include_sample_directory:
        if not settings.effective_allow_mock_mode:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Sample company directory is disabled in production mode. Use real public discovery or import authorized contacts.",
            )
        leads = search_sample_directory(
            industry=payload.industry,
            company_type=payload.company_type,
            location=payload.location,
            role=payload.role,
            objective=payload.objective,
        )
        warnings: List[str] = []
    else:
        leads, warnings = discover_public_companies(
            industry=payload.industry,
            company_type=payload.company_type,
            location=payload.location,
            role=payload.role,
            objective=payload.objective,
            profile_skills=list(profile.skills or []) if profile else [],
            profile_roles=list(profile.target_job_roles or []) if profile else [],
            profile_domain=profile.professional_domain if profile else "",
        )
        if not leads and warnings:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Public company discovery sources could not be reached: {' '.join(warnings)} You can still inspect any company website URL directly or import authorized contacts.",
            )

    companies_out = _persist_leads(db, user, leads)

    log_audit_event(
        db,
        user_id=user.id,
        action="outreach.discover_companies",
        resource_type="company",
        details={
            "industry": payload.industry,
            "location": payload.location,
            "role": payload.role,
            "count": len(companies_out),
            "sample_directory": payload.include_sample_directory,
        },
    )
    return [_serialize_company(c) for c in companies_out]


def inspect_company_website(
    db: Session, user: User, payload: InspectWebsiteRequest
) -> CompanyWithContactsResponse:
    try:
        lead = inspect_public_company_website(
            payload.website_url,
            company_name=payload.company_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Unable to inspect website ({type(exc).__name__}).",
        )

    persisted = _persist_leads(db, user, [lead])
    log_audit_event(
        db,
        user_id=user.id,
        action="outreach.inspect_website",
        resource_type="company",
        resource_id=str(persisted[0].id),
        details={"website": lead.website, "found_public_email": bool(lead.email)},
    )
    return _serialize_company(persisted[0])


def list_discovered_companies(db: Session, user: User) -> List[CompanyWithContactsResponse]:
    settings = get_settings()
    query = db.query(Company).filter(Company.user_id == user.id)
    if not settings.effective_allow_mock_mode:
        query = query.filter(Company.is_sample_data.is_(False))
    companies = query.order_by(Company.created_at.desc()).all()
    return [_serialize_company(c) for c in companies]


def import_user_contacts(
    db: Session, user: User, payload: ContactImportRequest
) -> List[CompanyWithContactsResponse]:
    suppressed_emails = {
        s.email.lower()
        for s in db.query(SuppressedRecipient).filter(SuppressedRecipient.user_id == user.id).all()
    }
    touched_companies: List[Company] = []

    for item in payload.items:
        company = (
            db.query(Company)
            .filter(Company.user_id == user.id, Company.name == item.company_name.strip())
            .first()
        )
        if not company:
            company = Company(
                user_id=user.id,
                name=item.company_name.strip(),
                industry=item.industry.strip(),
                company_type=item.company_type.strip(),
                location=item.location.strip(),
                website=item.website.strip(),
                opportunity_context=item.opportunity_context.strip(),
                source_name="User Provided List",
                source_url=item.source_url.strip(),
                is_sample_data=False,
            )
            db.add(company)
            db.flush()

        cleaned_email = item.email.strip().lower() if item.email and item.email.strip() else None
        opted_out = bool(cleaned_email and cleaned_email in suppressed_emails)
        v_status, v_notes = evaluate_contact_verification(
            email=cleaned_email,
            website=company.website,
            source_type="user_upload",
            opted_out=opted_out,
        )
        contact = Contact(
            user_id=user.id,
            company_id=company.id,
            full_name=item.contact_name.strip() if item.contact_name else None,
            role=item.role.strip(),
            email=cleaned_email,
            source_url=item.source_url.strip(),
            source_type="user_upload",
            verification_status=v_status,
            verification_notes=v_notes,
            opted_out=opted_out,
            is_sample_data=False,
        )
        db.add(contact)
        if company not in touched_companies:
            touched_companies.append(company)

    db.commit()
    for c in touched_companies:
        db.refresh(c)

    log_audit_event(
        db,
        user_id=user.id,
        action="outreach.contacts_imported",
        resource_type="contact",
        details={"imported_count": len(payload.items)},
    )
    return [_serialize_company(c) for c in touched_companies]


def verify_contact(db: Session, user: User, contact_id: int) -> ContactResponse:
    contact = (
        db.query(Contact)
        .filter(Contact.id == contact_id, Contact.user_id == user.id)
        .first()
    )
    if not contact:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contact not found.")

    suppressed = False
    if contact.email:
        suppressed = (
            db.query(SuppressedRecipient)
            .filter(SuppressedRecipient.user_id == user.id, SuppressedRecipient.email == contact.email.lower())
            .first()
            is not None
        )
    contact.opted_out = contact.opted_out or suppressed
    v_status, v_notes = evaluate_contact_verification(
        email=contact.email,
        website=contact.company.website if contact.company else "",
        source_type=contact.source_type,
        opted_out=contact.opted_out,
    )
    contact.verification_status = v_status
    contact.verification_notes = v_notes
    db.commit()
    db.refresh(contact)
    return _serialize_contact(contact, contact.company)


def generate_outreach_email(
    db: Session, user: User, payload: GenerateOutreachRequest
) -> OutreachEmailResponse:
    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()

    contact = None
    company = None
    if payload.contact_id is not None:
        contact = (
            db.query(Contact)
            .filter(Contact.id == payload.contact_id, Contact.user_id == user.id)
            .first()
        )
        if not contact:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Selected contact not found.")
        company = contact.company

    recipient_email = (
        str(payload.recipient_email).strip().lower()
        if payload.recipient_email
        else (contact.email.lower() if contact and contact.email else "")
    )
    if not recipient_email or not is_valid_email_format(recipient_email):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "No valid authorized email address is available for this contact. "
                "Smart Email Assistant never invents or guesses email addresses—please provide an authorized email address."
            ),
        )

    suppressed = (
        db.query(SuppressedRecipient)
        .filter(SuppressedRecipient.user_id == user.id, SuppressedRecipient.email == recipient_email)
        .first()
    )
    if suppressed or (contact and contact.opted_out):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Recipient {recipient_email} has opted out or is suppressed. Outreach generation blocked.",
        )

    company_name = (payload.company_name or (company.name if company else "")).strip() or "Target Organization"
    company_industry = payload.company_industry or (company.industry if company else "")
    company_website = payload.company_website or (company.website if company else "")
    opp_context = payload.opportunity_context or (company.opportunity_context if company else "")
    recipient_name = payload.recipient_name or (contact.full_name if contact and contact.full_name else "")
    recipient_role = payload.recipient_role or (contact.role if contact else "Hiring Team")

    campaign = None
    if payload.campaign_id:
        campaign = (
            db.query(Campaign)
            .filter(Campaign.id == payload.campaign_id, Campaign.user_id == user.id)
            .first()
        )
    if not campaign:
        campaign = Campaign(
            user_id=user.id,
            name=(payload.campaign_name or f"{payload.objective.replace('_', ' ').title()} - {company_name}")[:250],
            objective=payload.objective,
            target_industry=company_industry,
            target_location=company.location if company else "",
            target_role=recipient_role,
        )
        db.add(campaign)
        db.flush()

    profile_dict = {
        "full_name": user.full_name,
        "headline": profile.headline if profile else "",
        "skills": list(profile.skills or []) if profile else [],
        "experience": profile.experience if profile else "",
        "education": profile.education if profile else "",
        "professional_domain": profile.professional_domain if profile else "",
        "target_job_roles": list(profile.target_job_roles or []) if profile else [],
        "freelance_services": list(profile.freelance_services or []) if profile else [],
        "portfolio_url": profile.portfolio_url if profile else "",
        "linkedin_url": profile.linkedin_url if profile else "",
        "objective": profile.objective if profile else payload.objective,
    }
    campaign_id_val = campaign.id
    company_id_val = company.id if company else None
    contact_id_val = contact.id if contact else None
    is_demo_val = bool(contact.is_sample_data if contact else recipient_email.endswith(".example.com"))
    user_id = user.id

    # Commit campaign creation if new, then release DB lock before slow Gemini API call
    safe_commit(db, operation_name="outreach_campaign_prepare")
    db.rollback()

    ai = get_ai_provider()
    generated = ai.generate_cold_email(
        profile_data=profile_dict,
        objective=payload.objective,
        company_data={
            "name": company_name,
            "industry": company_industry,
            "website": company_website,
            "opportunity_context": opp_context,
        },
        contact_data={"full_name": recipient_name, "role": recipient_role},
        tone=payload.tone,
        custom_notes=payload.custom_notes,
    )

    outreach = OutreachEmail(
        user_id=user_id,
        campaign_id=campaign_id_val,
        company_id=company_id_val,
        contact_id=contact_id_val,
        recipient_name=recipient_name,
        recipient_email=recipient_email,
        company_name=company_name,
        subject=generated.subject,
        body=generated.full_body,
        personalization_notes=generated.personalization_notes,
        ai_provider_used=ai.provider_name,
        status="draft",
        approved_by_user=False,
        is_demo=is_demo_val,
    )
    db.add(outreach)
    safe_commit(db, operation_name="outreach_draft_save")
    db.refresh(outreach)

    log_audit_event(
        db,
        user_id=user_id,
        action="outreach.generated",
        resource_type="outreach_email",
        resource_id=str(outreach.id),
        details={
            "campaign_id": campaign_id_val,
            "recipient_email": outreach.recipient_email,
            "ai_provider": ai.provider_name,
        },
    )
    return OutreachEmailResponse.model_validate(outreach)


def list_campaigns(db: Session, user: User) -> List[CampaignResponse]:
    settings = get_settings()
    campaigns = (
        db.query(Campaign)
        .filter(Campaign.user_id == user.id)
        .order_by(Campaign.created_at.desc())
        .all()
    )
    responses: List[CampaignResponse] = []
    for c in campaigns:
        emails = c.emails if settings.effective_allow_mock_mode else [e for e in c.emails if not e.is_demo]
        if not settings.effective_allow_mock_mode and not emails:
            continue
        resp = CampaignResponse.model_validate(c)
        resp.emails = [OutreachEmailResponse.model_validate(e) for e in emails]
        responses.append(resp)
    return responses


def update_outreach_email(
    db: Session, user: User, email_id: int, payload: OutreachEmailUpdateRequest
) -> OutreachEmailResponse:
    email = (
        db.query(OutreachEmail)
        .filter(OutreachEmail.id == email_id, OutreachEmail.user_id == user.id)
        .first()
    )
    if not email:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Outreach email draft not found.")
    if email.status == "sent":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Sent emails cannot be edited.")

    email.subject = payload.subject.strip()
    email.body = payload.body.strip()
    email.status = "draft"
    email.approved_by_user = False
    email.approved_at = None
    db.commit()
    db.refresh(email)
    return OutreachEmailResponse.model_validate(email)


def approve_or_reject_outreach(
    db: Session, user: User, payload: OutreachApprovalRequest
) -> OutreachEmailResponse:
    email = (
        db.query(OutreachEmail)
        .filter(OutreachEmail.id == payload.outreach_email_id, OutreachEmail.user_id == user.id)
        .first()
    )
    if not email:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Outreach email not found.")
    if email.status == "sent":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email has already been sent.")

    if payload.action == "approve":
        email.status = "approved"
        email.approved_by_user = True
        email.approved_at = datetime.now(timezone.utc)
    else:
        email.status = "rejected"
        email.approved_by_user = False
        email.approved_at = None

    db.commit()
    db.refresh(email)

    log_audit_event(
        db,
        user_id=user.id,
        action=f"outreach.{payload.action}d",
        resource_type="outreach_email",
        resource_id=str(email.id),
        details={"recipient_email": email.recipient_email},
    )
    return OutreachEmailResponse.model_validate(email)


def send_outreach_email(
    db: Session, user: User, payload: OutreachSendRequest
) -> OutreachEmailResponse:
    email = (
        db.query(OutreachEmail)
        .filter(OutreachEmail.id == payload.outreach_email_id, OutreachEmail.user_id == user.id)
        .first()
    )
    if not email:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Outreach email not found.")

    # 1. Explicit approval enforcement
    if email.status != "approved" or not email.approved_by_user:
        log_audit_event(
            db,
            user_id=user.id,
            action="outreach.send_blocked_unapproved",
            resource_type="outreach_email",
            resource_id=str(email.id),
            status="denied",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Explicit user approval is required before sending this outreach email.",
        )

    # 2. Opt-out / bounce suppression enforcement
    recipient_lower = email.recipient_email.lower()
    suppressed = (
        db.query(SuppressedRecipient)
        .filter(SuppressedRecipient.user_id == user.id, SuppressedRecipient.email == recipient_lower)
        .first()
    )
    if suppressed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Sending blocked: {recipient_lower} is suppressed ({suppressed.reason}).",
        )

    # 3. Duplicate sending prevention
    since_24h = datetime.now(timezone.utc) - timedelta(hours=24)
    duplicate = (
        db.query(OutreachEmail)
        .filter(
            OutreachEmail.user_id == user.id,
            OutreachEmail.recipient_email == recipient_lower,
            OutreachEmail.status == "sent",
            OutreachEmail.id != email.id,
            (
                (OutreachEmail.campaign_id == email.campaign_id)
                | (OutreachEmail.sent_at >= since_24h)
            ),
        )
        .first()
    )
    if duplicate:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Duplicate send prevented: an outreach email was already sent to {recipient_lower} "
                f"in this campaign or within the last 24 hours."
            ),
        )

    # 4. Daily outreach limit enforcement
    start_of_day = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    sent_today = (
        db.query(OutreachEmail)
        .filter(
            OutreachEmail.user_id == user.id,
            OutreachEmail.status == "sent",
            OutreachEmail.sent_at >= start_of_day,
        )
        .count()
    )
    if sent_today >= user.daily_send_limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Daily outreach limit reached ({sent_today}/{user.daily_send_limit}).",
        )

    # 5. Connected account & explicit gmail.send scope enforcement
    account = get_active_account(db, user, payload.email_account_id)
    if not account:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No connected Gmail account found. Connect your Gmail account in Settings before sending.",
        )

    ensure_send_permission(account)

    # Snapshot plain values and release DB read transaction BEFORE calling Gmail API
    email_id = email.id
    email_subject = email.subject
    email_body = email.body
    email_recipient_name = email.recipient_name
    email_company_name = email.company_name
    email_is_demo = email.is_demo
    account_id = account.id
    account_provider = account.provider
    account_email = account.email_address
    user_id = user.id
    user_full_name = user.full_name

    provider = get_email_provider(account_provider)
    access_token = get_valid_access_token(db, account)
    db.rollback()

    try:
        result = provider.send_message(
            access_token=access_token,
            from_email=account_email,
            to_email=recipient_lower,
            subject=email_subject,
            body_text=email_body,
        )
    except EmailProviderPermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except Exception as exc:
        err_msg = f"Provider send failed ({type(exc).__name__}). Delivery was not completed."
        failed_email = (
            db.query(OutreachEmail)
            .filter(OutreachEmail.id == email_id, OutreachEmail.user_id == user_id)
            .first()
        )
        if failed_email:
            failed_email.status = "failed"
            failed_email.error_message = err_msg
            safe_commit(db, operation_name="outreach_mark_failed")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=err_msg,
        )

    # Commit sent state immediately in a short transaction BEFORE any optional Gemini follow-up call
    now = datetime.now(timezone.utc)
    email = (
        db.query(OutreachEmail)
        .filter(OutreachEmail.id == email_id, OutreachEmail.user_id == user_id)
        .first()
    )
    email.status = "sent"
    email.sent_at = now
    email.email_account_id = account_id
    email.provider_message_id = result.provider_message_id
    email.provider_thread_id = result.provider_thread_id
    email.delivery_mode = result.delivery_mode
    email.is_demo = result.is_demo or email_is_demo
    email.error_message = None
    safe_commit(db, operation_name="outreach_mark_sent")
    db.refresh(email)
    response_payload = OutreachEmailResponse.model_validate(email)

    if payload.create_followup:
        # Generate follow-up draft OUTSIDE any DB transaction, then persist in its own short commit
        db.rollback()
        suggested_subj = f"Re: {email_subject}"
        suggested_body = ""
        try:
            ai = get_ai_provider()
            fu_draft = ai.generate_followup(
                user_name=user_full_name,
                recipient_name=email_recipient_name,
                company_name=email_company_name,
                original_subject=email_subject,
                days_since_sent=payload.followup_interval_days,
                attempt_number=1,
            )
            suggested_subj = fu_draft.subject
            suggested_body = fu_draft.body
        except Exception:
            suggested_body = ""

        fu = FollowUp(
            user_id=user_id,
            outreach_email_id=email_id,
            provider_thread_id=result.provider_thread_id,
            recipient_name=email_recipient_name,
            recipient_email=recipient_lower,
            company_name=email_company_name,
            original_subject=email_subject,
            interval_days=payload.followup_interval_days,
            due_at=now + timedelta(days=payload.followup_interval_days),
            suggested_subject=suggested_subj,
            suggested_body=suggested_body,
            auto_send_permitted=False,
            is_demo=response_payload.is_demo,
            status="pending",
        )
        db.add(fu)
        safe_commit(db, operation_name="outreach_create_followup")

    log_audit_event(
        db,
        user_id=user_id,
        action="outreach.sent",
        resource_type="outreach_email",
        resource_id=str(email_id),
        details={
            "recipient_email": recipient_lower,
            "delivery_mode": result.delivery_mode,
            "is_demo": response_payload.is_demo,
        },
    )
    return response_payload


def add_suppressed_recipient(
    db: Session, user: User, payload: OptOutRequest
) -> SuppressedRecipientResponse:
    email_lower = payload.email.strip().lower()
    existing = (
        db.query(SuppressedRecipient)
        .filter(SuppressedRecipient.user_id == user.id, SuppressedRecipient.email == email_lower)
        .first()
    )
    if existing:
        existing.reason = payload.reason
        existing.notes = payload.notes.strip()
        sup = existing
    else:
        sup = SuppressedRecipient(
            user_id=user.id,
            email=email_lower,
            reason=payload.reason,
            notes=payload.notes.strip(),
        )
        db.add(sup)

    contacts = (
        db.query(Contact)
        .filter(Contact.user_id == user.id, Contact.email == email_lower)
        .all()
    )
    for c in contacts:
        c.opted_out = True
        c.verification_status = "opted_out"
        c.verification_notes = f"Suppressed ({payload.reason})."

    db.commit()
    db.refresh(sup)

    check_replies_and_update_status(db, user)

    log_audit_event(
        db,
        user_id=user.id,
        action="outreach.recipient_suppressed",
        resource_type="suppressed_recipient",
        resource_id=str(sup.id),
        details={"email": email_lower, "reason": payload.reason},
    )
    return SuppressedRecipientResponse.model_validate(sup)


def list_suppressed_recipients(db: Session, user: User) -> List[SuppressedRecipientResponse]:
    items = (
        db.query(SuppressedRecipient)
        .filter(SuppressedRecipient.user_id == user.id)
        .order_by(SuppressedRecipient.created_at.desc())
        .all()
    )
    return [SuppressedRecipientResponse.model_validate(i) for i in items]
