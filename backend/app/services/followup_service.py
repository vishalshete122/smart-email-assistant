"""Follow-up tracking, automatic reply/bounce/opt-out cancellation, and approval-gated real sending."""

from datetime import datetime, timedelta, timezone
from typing import List

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.audit import log_audit_event
from app.core.config import get_settings
from app.database.session import safe_commit
from app.integrations.ai_provider import get_ai_provider
from app.integrations.email_provider import EmailProviderPermissionError, get_email_provider
from app.models.company import SuppressedRecipient
from app.models.followup import FollowUp
from app.models.inbox import InboxMessage
from app.models.user import User
from app.schemas.followup import FollowUpCreateRequest, FollowUpResponse, FollowUpUpdateRequest
from app.services.email_account_service import (
    ensure_send_permission,
    get_active_account,
    get_valid_access_token,
)

BOUNCE_SENDERS = ("mailer-daemon", "postmaster", "mail-daemon")
BOUNCE_KEYWORDS = (
    "delivery status notification (failure)",
    "address not found",
    "undeliverable",
    "mail delivery subsystem",
    "delivery incomplete",
    "550 5.1.1",
)
OPTOUT_KEYWORDS = (
    "unsubscribe",
    "remove me from your list",
    "stop emailing",
    "do not contact",
    "please opt me out",
    "opt out",
)


def _ensure_aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _serialize_followup(f: FollowUp) -> FollowUpResponse:
    now = datetime.now(timezone.utc)
    due = _ensure_aware(f.due_at)
    is_overdue = f.status in ("pending", "overdue") and due <= now
    resp = FollowUpResponse.model_validate(f)
    resp.is_overdue = is_overdue
    return resp


def _record_suppression_if_missing(db: Session, user_id: int, email: str, reason: str, notes: str) -> None:
    existing = (
        db.query(SuppressedRecipient)
        .filter(SuppressedRecipient.user_id == user_id, SuppressedRecipient.email == email.lower())
        .first()
    )
    if not existing:
        db.add(SuppressedRecipient(user_id=user_id, email=email.lower(), reason=reason, notes=notes))


def check_replies_and_update_status(db: Session, user: User) -> dict:
    """Detect incoming replies, bounces, and opt-outs; cancel/suppress follow-ups and flag overdue items."""
    now = datetime.now(timezone.utc)
    active_followups = (
        db.query(FollowUp)
        .filter(
            FollowUp.user_id == user.id,
            FollowUp.status.in_(["pending", "overdue", "approved"]),
        )
        .all()
    )

    suppressed_emails = {
        s.email.lower()
        for s in db.query(SuppressedRecipient).filter(SuppressedRecipient.user_id == user.id).all()
    }

    inbound_messages = (
        db.query(InboxMessage)
        .filter(InboxMessage.user_id == user.id, InboxMessage.direction == "inbound")
        .all()
    )

    cancelled_by_reply = 0
    suppressed_count = 0
    overdue_count = 0
    dirty = False

    for fu in active_followups:
        recipient_lower = fu.recipient_email.lower()
        created_at = _ensure_aware(fu.created_at)

        # 1. Existing suppression check
        if recipient_lower in suppressed_emails:
            fu.status = "suppressed"
            fu.cancellation_reason = "Recipient is on the opt-out or bounce suppression list."
            suppressed_count += 1
            dirty = True
            continue

        # 2. Automatic bounce detection in inbox (mailer-daemon / delivery failure referencing recipient)
        bounce_msg = None
        for m in inbound_messages:
            sender_l = (m.sender_email or "").lower()
            subj_l = (m.subject or "").lower()
            body_l = (m.body_text or "").lower()
            is_bounce_sender = any(token in sender_l for token in BOUNCE_SENDERS)
            is_bounce_text = any(kw in subj_l or kw in body_l for kw in BOUNCE_KEYWORDS)
            if (is_bounce_sender or is_bounce_text) and recipient_lower in body_l:
                bounce_msg = m
                break

        if bounce_msg:
            _record_suppression_if_missing(
                db,
                user.id,
                recipient_lower,
                "bounce",
                f"Auto-detected delivery bounce: '{bounce_msg.subject[:120]}'",
            )
            suppressed_emails.add(recipient_lower)
            fu.status = "suppressed"
            fu.cancellation_reason = f"Delivery bounce detected ('{bounce_msg.subject}'). Automatically suppressed."
            suppressed_count += 1
            dirty = True
            continue

        # 3. Incoming reply & opt-out detection
        matching_reply = None
        for r in inbound_messages:
            if (r.sender_email or "").lower() != recipient_lower:
                continue
            recv_at = _ensure_aware(r.received_at)
            same_thread = bool(fu.provider_thread_id and r.provider_thread_id == fu.provider_thread_id)
            if same_thread or recv_at >= created_at:
                matching_reply = r
                break

        if matching_reply:
            reply_body_l = (matching_reply.body_text or "").lower()
            if any(kw in reply_body_l for kw in OPTOUT_KEYWORDS):
                _record_suppression_if_missing(
                    db,
                    user.id,
                    recipient_lower,
                    "opt_out",
                    f"Auto-detected opt-out in reply '{matching_reply.subject[:120]}'",
                )
                suppressed_emails.add(recipient_lower)
                fu.status = "suppressed"
                fu.cancellation_reason = f"Recipient requested opt-out in '{matching_reply.subject}'. Suppressed."
                suppressed_count += 1
            else:
                fu.status = "cancelled_reply_received"
                fu.cancellation_reason = f"Reply received from {matching_reply.sender_email} on '{matching_reply.subject}'."
                cancelled_by_reply += 1
            dirty = True
            continue

        # 4. Overdue transition
        if fu.status == "pending" and _ensure_aware(fu.due_at) <= now:
            fu.status = "overdue"
            overdue_count += 1
            dirty = True
        elif fu.status == "overdue":
            overdue_count += 1

    # Only acquire a SQLite write lock when at least one follow-up actually changed state
    if dirty:
        safe_commit(db, operation_name="followup_status_update")
    return {
        "checked": len(active_followups),
        "cancelled_by_reply": cancelled_by_reply,
        "suppressed": suppressed_count,
        "overdue": overdue_count,
    }


def list_followups(db: Session, user: User) -> List[FollowUpResponse]:
    settings = get_settings()
    check_replies_and_update_status(db, user)
    query = db.query(FollowUp).filter(FollowUp.user_id == user.id)
    if not settings.effective_allow_mock_mode:
        query = query.filter(FollowUp.is_demo.is_(False))
    items = query.order_by(FollowUp.due_at.asc()).all()
    return [_serialize_followup(f) for f in items]


def create_followup(db: Session, user: User, payload: FollowUpCreateRequest) -> FollowUpResponse:
    recipient_lower = payload.recipient_email.strip().lower()
    suppressed = (
        db.query(SuppressedRecipient)
        .filter(SuppressedRecipient.user_id == user.id, SuppressedRecipient.email == recipient_lower)
        .first()
    )
    if suppressed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot schedule follow-up: {recipient_lower} is suppressed ({suppressed.reason}).",
        )

    user_id = user.id
    user_full_name = user.full_name
    db.rollback()

    ai = get_ai_provider()
    draft = ai.generate_followup(
        user_name=user_full_name,
        recipient_name=payload.recipient_name,
        company_name=payload.company_name,
        original_subject=payload.original_subject,
        days_since_sent=payload.interval_days,
        attempt_number=1,
    )

    due_at = datetime.now(timezone.utc) + timedelta(days=payload.interval_days)
    fu = FollowUp(
        user_id=user_id,
        outreach_email_id=payload.outreach_email_id,
        inbox_message_id=payload.inbox_message_id,
        recipient_name=payload.recipient_name.strip(),
        recipient_email=recipient_lower,
        company_name=payload.company_name.strip(),
        original_subject=payload.original_subject.strip(),
        interval_days=payload.interval_days,
        due_at=due_at,
        suggested_subject=draft.subject,
        suggested_body=draft.body,
        auto_send_permitted=payload.auto_send_permitted,
        is_demo=recipient_lower.endswith(".example.com"),
        status="pending",
    )
    db.add(fu)
    safe_commit(db, operation_name="followup_create")
    db.refresh(fu)

    log_audit_event(
        db,
        user_id=user_id,
        action="followup.created",
        resource_type="followup",
        resource_id=str(fu.id),
        details={"recipient_email": fu.recipient_email, "interval_days": fu.interval_days},
    )
    return _serialize_followup(fu)


def update_followup(
    db: Session, user: User, followup_id: int, payload: FollowUpUpdateRequest
) -> FollowUpResponse:
    fu = (
        db.query(FollowUp)
        .filter(FollowUp.id == followup_id, FollowUp.user_id == user.id)
        .first()
    )
    if not fu:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Follow-up not found.")

    if payload.interval_days is not None:
        fu.interval_days = payload.interval_days
        fu.due_at = _ensure_aware(fu.created_at) + timedelta(days=payload.interval_days)
    if payload.suggested_subject is not None:
        fu.suggested_subject = payload.suggested_subject.strip()
        fu.approved_by_user = False
    if payload.suggested_body is not None:
        fu.suggested_body = payload.suggested_body.strip()
        fu.approved_by_user = False
    if payload.auto_send_permitted is not None:
        fu.auto_send_permitted = payload.auto_send_permitted
    if payload.approve is True:
        if fu.status in ("suppressed", "cancelled_reply_received", "sent"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot approve follow-up in status '{fu.status}'.",
            )
        if not (fu.suggested_body or "").strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Generate or write a follow-up message body before approving.",
            )
        fu.approved_by_user = True
        fu.approved_at = datetime.now(timezone.utc)
        fu.status = "approved"

    db.commit()
    db.refresh(fu)
    return _serialize_followup(fu)


def suggest_followup_draft(db: Session, user: User, followup_id: int) -> FollowUpResponse:
    fu = (
        db.query(FollowUp)
        .filter(FollowUp.id == followup_id, FollowUp.user_id == user.id)
        .first()
    )
    if not fu:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Follow-up not found.")

    elapsed_days = max(1, (datetime.now(timezone.utc) - _ensure_aware(fu.created_at)).days)
    user_id = user.id
    user_full_name = user.full_name
    fu_recipient_name = fu.recipient_name
    fu_company_name = fu.company_name
    fu_original_subject = fu.original_subject
    fu_attempt_number = fu.attempt_number
    db.rollback()

    ai = get_ai_provider()
    draft = ai.generate_followup(
        user_name=user_full_name,
        recipient_name=fu_recipient_name,
        company_name=fu_company_name,
        original_subject=fu_original_subject,
        days_since_sent=elapsed_days,
        attempt_number=fu_attempt_number,
    )
    fu = (
        db.query(FollowUp)
        .filter(FollowUp.id == followup_id, FollowUp.user_id == user_id)
        .first()
    )
    if not fu:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Follow-up not found.")
    fu.suggested_subject = draft.subject
    fu.suggested_body = draft.body
    fu.approved_by_user = False
    if fu.status == "approved":
        fu.status = "pending"
    safe_commit(db, operation_name="followup_suggest_save")
    db.refresh(fu)
    return _serialize_followup(fu)


def cancel_followup(db: Session, user: User, followup_id: int, reason: str = "Cancelled by user.") -> FollowUpResponse:
    fu = (
        db.query(FollowUp)
        .filter(FollowUp.id == followup_id, FollowUp.user_id == user.id)
        .first()
    )
    if not fu:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Follow-up not found.")
    fu.status = "cancelled"
    fu.cancellation_reason = reason
    db.commit()
    db.refresh(fu)
    log_audit_event(
        db,
        user_id=user.id,
        action="followup.cancelled",
        resource_type="followup",
        resource_id=str(fu.id),
        details={"reason": reason},
    )
    return _serialize_followup(fu)


def send_followup(db: Session, user: User, followup_id: int) -> FollowUpResponse:
    check_replies_and_update_status(db, user)

    fu = (
        db.query(FollowUp)
        .filter(FollowUp.id == followup_id, FollowUp.user_id == user.id)
        .first()
    )
    if not fu:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Follow-up not found.")

    if fu.status == "cancelled_reply_received":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Follow-up was automatically cancelled because a reply has already been received.",
        )
    if fu.status == "suppressed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Recipient is suppressed due to opt-out or bounce. Follow-up blocked.",
        )
    if fu.status == "sent":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This follow-up was already sent.")

    explicitly_permitted = fu.approved_by_user or (
        fu.auto_send_permitted and user.auto_followup_send_enabled
    )
    if not explicitly_permitted:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Follow-up cannot be sent without explicit user approval or user-configured auto-follow-up permission.",
        )

    account = get_active_account(db, user)
    if not account:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active Gmail account connected. Connect your Gmail account in Settings first.",
        )

    ensure_send_permission(account)

    user_id = user.id
    account_provider = account.provider
    account_email = account.email_address
    fu_recipient_email = fu.recipient_email
    fu_subject = fu.suggested_subject or f"Re: {fu.original_subject}"
    fu_body = fu.suggested_body
    fu_thread_id = fu.provider_thread_id

    provider = get_email_provider(account_provider)
    access_token = get_valid_access_token(db, account)
    # Release DB transaction before external email dispatch
    db.rollback()

    try:
        result = provider.send_message(
            access_token=access_token,
            from_email=account_email,
            to_email=fu_recipient_email,
            subject=fu_subject,
            body_text=fu_body,
            thread_id=fu_thread_id,
        )
    except EmailProviderPermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to send follow-up via {account_provider} ({type(exc).__name__}).",
        )

    fu = (
        db.query(FollowUp)
        .filter(FollowUp.id == followup_id, FollowUp.user_id == user_id)
        .first()
    )
    fu.status = "sent"
    fu.sent_at = datetime.now(timezone.utc)
    fu.is_demo = result.is_demo
    safe_commit(db, operation_name="followup_mark_sent")
    db.refresh(fu)

    log_audit_event(
        db,
        user_id=user_id,
        action="followup.sent",
        resource_type="followup",
        resource_id=str(fu.id),
        details={"recipient_email": fu.recipient_email, "delivery_mode": result.delivery_mode},
    )
    return _serialize_followup(fu)
