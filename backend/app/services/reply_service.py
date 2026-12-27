"""AI Professional Reply Generator service with editable drafts, Gmail threading, and mandatory approval."""

from datetime import datetime, timezone
from typing import List

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.audit import log_audit_event
from app.core.config import get_settings
from app.database.session import safe_commit
from app.integrations.ai_provider import get_ai_provider
from app.integrations.email_provider import EmailProviderPermissionError, get_email_provider
from app.models.inbox import InboxMessage
from app.models.reply import ReplyDraft
from app.models.user import User, UserProfile
from app.schemas.reply import (
    ApproveReplyRequest,
    GenerateReplyRequest,
    ImproveReplyRequest,
    ReplyDraftResponse,
    SendReplyRequest,
    UpdateReplyDraftRequest,
)
from app.services.email_account_service import (
    ensure_send_permission,
    get_active_account,
    get_valid_access_token,
)


def generate_reply_draft(
    db: Session, user: User, payload: GenerateReplyRequest
) -> ReplyDraftResponse:
    inbox_msg = None
    if payload.inbox_message_id is not None:
        inbox_msg = (
            db.query(InboxMessage)
            .filter(InboxMessage.id == payload.inbox_message_id, InboxMessage.user_id == user.id)
            .first()
        )
        if not inbox_msg:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Referenced inbox message not found.")

    recipient_email = (
        str(payload.recipient_email).strip().lower()
        if payload.recipient_email
        else (inbox_msg.sender_email if inbox_msg else "")
    )
    if not recipient_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide either an inbox_message_id or a recipient_email.",
        )

    orig_subject = payload.original_subject or (inbox_msg.subject if inbox_msg else "Follow-up")
    orig_body = payload.original_body or (inbox_msg.body_text if inbox_msg else "")

    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    profile_dict = (
        {
            "headline": profile.headline,
            "skills": profile.skills,
            "professional_domain": profile.professional_domain,
        }
        if profile
        else None
    )

    inbox_msg_id = inbox_msg.id if inbox_msg else None
    inbox_acct_id = inbox_msg.email_account_id if inbox_msg else None
    inbox_is_demo = bool(inbox_msg.is_demo if inbox_msg else recipient_email.endswith(".example.com"))
    user_id = user.id
    user_full_name = user.full_name

    # Release read snapshot before calling external Gemini API
    db.rollback()

    ai = get_ai_provider()
    generated = ai.generate_reply(
        user_name=user_full_name,
        original_subject=orig_subject,
        original_body=orig_body,
        user_hint=payload.user_hint,
        tone=payload.tone,
        user_profile=profile_dict,
    )

    draft = ReplyDraft(
        user_id=user_id,
        inbox_message_id=inbox_msg_id,
        email_account_id=inbox_acct_id,
        recipient_email=recipient_email,
        original_subject=orig_subject,
        original_body_excerpt=orig_body[:600],
        user_hint=payload.user_hint,
        tone=payload.tone,
        subject=generated.subject,
        body=generated.body,
        ai_provider_used=ai.provider_name,
        status="draft",
        approved_by_user=False,
        is_demo=inbox_is_demo,
    )
    db.add(draft)
    safe_commit(db, operation_name="reply_generate_save")
    db.refresh(draft)

    log_audit_event(
        db,
        user_id=user.id,
        action="reply.generated",
        resource_type="reply_draft",
        resource_id=str(draft.id),
        details={"tone": payload.tone, "ai_provider": ai.provider_name},
    )
    return ReplyDraftResponse.model_validate(draft)


def improve_reply_draft(
    db: Session, user: User, payload: ImproveReplyRequest
) -> ReplyDraftResponse:
    draft = (
        db.query(ReplyDraft)
        .filter(ReplyDraft.id == payload.draft_id, ReplyDraft.user_id == user.id)
        .first()
    )
    if not draft:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reply draft not found.")
    if draft.status == "sent":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Sent replies cannot be modified.")

    target_tone = payload.tone or draft.tone
    draft_id = draft.id
    draft_subject = draft.subject
    draft_body = draft.body
    draft_orig_excerpt = draft.original_body_excerpt
    draft_user_hint = draft.user_hint
    user_id = user.id
    user_full_name = user.full_name

    # Release read snapshot before calling Gemini API
    db.rollback()

    ai = get_ai_provider()
    improved = ai.improve_reply(
        user_name=user_full_name,
        subject=draft_subject,
        body=draft_body,
        action=payload.action,
        tone=target_tone,
        original_body=draft_orig_excerpt,
        user_hint=draft_user_hint,
        extra_instruction=payload.extra_instruction,
    )

    draft = (
        db.query(ReplyDraft)
        .filter(ReplyDraft.id == draft_id, ReplyDraft.user_id == user_id)
        .first()
    )
    if not draft:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reply draft not found.")
    draft.subject = improved.subject
    draft.body = improved.body
    draft.tone = target_tone
    draft.ai_provider_used = ai.provider_name
    draft.status = "draft"
    draft.approved_by_user = False
    draft.approved_at = None
    safe_commit(db, operation_name="reply_improve_save")
    db.refresh(draft)
    return ReplyDraftResponse.model_validate(draft)


def list_reply_drafts(db: Session, user: User) -> List[ReplyDraftResponse]:
    settings = get_settings()
    query = db.query(ReplyDraft).filter(ReplyDraft.user_id == user.id)
    if not settings.effective_allow_mock_mode:
        query = query.filter(ReplyDraft.is_demo.is_(False))
    drafts = query.order_by(ReplyDraft.updated_at.desc()).limit(50).all()
    return [ReplyDraftResponse.model_validate(d) for d in drafts]


def update_reply_draft(
    db: Session, user: User, draft_id: int, payload: UpdateReplyDraftRequest
) -> ReplyDraftResponse:
    draft = (
        db.query(ReplyDraft)
        .filter(ReplyDraft.id == draft_id, ReplyDraft.user_id == user.id)
        .first()
    )
    if not draft:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reply draft not found.")
    if draft.status == "sent":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Sent replies cannot be edited.")

    draft.subject = payload.subject.strip()
    draft.body = payload.body.strip()
    if payload.tone:
        draft.tone = payload.tone
    draft.status = "draft"
    draft.approved_by_user = False
    draft.approved_at = None
    db.commit()
    db.refresh(draft)
    return ReplyDraftResponse.model_validate(draft)


def approve_reply_draft(db: Session, user: User, payload: ApproveReplyRequest) -> ReplyDraftResponse:
    draft = (
        db.query(ReplyDraft)
        .filter(ReplyDraft.id == payload.draft_id, ReplyDraft.user_id == user.id)
        .first()
    )
    if not draft:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reply draft not found.")
    if draft.status == "sent":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reply has already been sent.")

    draft.status = "approved"
    draft.approved_by_user = True
    draft.approved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(draft)

    log_audit_event(
        db,
        user_id=user.id,
        action="reply.approved",
        resource_type="reply_draft",
        resource_id=str(draft.id),
        details={"recipient_email": draft.recipient_email},
    )
    return ReplyDraftResponse.model_validate(draft)


def send_reply_draft(db: Session, user: User, payload: SendReplyRequest) -> ReplyDraftResponse:
    draft = (
        db.query(ReplyDraft)
        .filter(ReplyDraft.id == payload.draft_id, ReplyDraft.user_id == user.id)
        .first()
    )
    if not draft:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reply draft not found.")
    if draft.status == "sent":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This reply has already been sent.")

    if draft.status != "approved" or not draft.approved_by_user:
        log_audit_event(
            db,
            user_id=user.id,
            action="reply.send_blocked_unapproved",
            resource_type="reply_draft",
            resource_id=str(draft.id),
            status="denied",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Explicit user approval is required before sending this reply.",
        )

    account = get_active_account(db, user, payload.email_account_id or draft.email_account_id)
    if not account:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active Gmail account connected. Connect your Gmail account in Settings before sending.",
        )

    # Enforce explicit gmail.send scope before sending
    ensure_send_permission(account)

    orig = None
    thread_id = None
    in_reply_to = None
    if draft.inbox_message_id:
        orig = (
            db.query(InboxMessage)
            .filter(InboxMessage.id == draft.inbox_message_id, InboxMessage.user_id == user.id)
            .first()
        )
        if orig:
            thread_id = orig.provider_thread_id
            in_reply_to = orig.rfc_message_id or None

    orig_thread_db_id = orig.thread_id if orig else None
    draft_id = draft.id
    draft_recipient = draft.recipient_email
    draft_subject = draft.subject
    draft_body = draft.body
    draft_is_demo = draft.is_demo
    account_id = account.id
    account_provider = account.provider
    account_email = account.email_address
    user_id = user.id
    user_full_name = user.full_name

    provider = get_email_provider(account_provider)
    access_token = get_valid_access_token(db, account)
    # Release DB read transaction BEFORE sending via Gmail API
    db.rollback()

    try:
        result = provider.send_message(
            access_token=access_token,
            from_email=account_email,
            to_email=draft_recipient,
            subject=draft_subject,
            body_text=draft_body,
            thread_id=thread_id,
            in_reply_to=in_reply_to,
            references=in_reply_to,
        )
    except EmailProviderPermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except Exception as exc:
        failed_draft = (
            db.query(ReplyDraft)
            .filter(ReplyDraft.id == draft_id, ReplyDraft.user_id == user_id)
            .first()
        )
        if failed_draft:
            failed_draft.status = "failed"
            safe_commit(db, operation_name="reply_mark_failed")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to send reply via {account_provider} ({type(exc).__name__}). Status was NOT marked sent.",
        )

    now = datetime.now(timezone.utc)
    draft = (
        db.query(ReplyDraft)
        .filter(ReplyDraft.id == draft_id, ReplyDraft.user_id == user_id)
        .first()
    )
    draft.status = "sent"
    draft.sent_at = now
    draft.email_account_id = account_id
    draft.provider_message_id = result.provider_message_id
    draft.delivery_mode = result.delivery_mode
    draft.is_demo = result.is_demo or draft_is_demo

    # Append sent reply to conversation thread locally so complete thread history stays accurate
    if orig_thread_db_id:
        existing_sent = (
            db.query(InboxMessage)
            .filter(
                InboxMessage.email_account_id == account_id,
                InboxMessage.provider_message_id == result.provider_message_id,
            )
            .first()
        )
        if not existing_sent:
            db.add(
                InboxMessage(
                    user_id=user_id,
                    email_account_id=account_id,
                    thread_id=orig_thread_db_id,
                    provider_message_id=result.provider_message_id,
                    provider_thread_id=result.provider_thread_id,
                    sender_name=user_full_name,
                    sender_email=account_email.lower(),
                    recipient_email=draft_recipient,
                    subject=draft_subject,
                    snippet=draft_body[:200],
                    body_text=draft_body,
                    body_html_sanitized="",
                    received_at=now,
                    direction="outbound",
                    category="NORMAL",
                    priority_score=50,
                    ai_summary="Sent reply from Smart Email Assistant.",
                    classification_reason="Outbound reply",
                    security_flags=[],
                    is_read=True,
                    is_demo=result.is_demo,
                )
            )

    safe_commit(db, operation_name="reply_mark_sent")
    db.refresh(draft)

    log_audit_event(
        db,
        user_id=user_id,
        action="reply.sent",
        resource_type="reply_draft",
        resource_id=str(draft.id),
        details={"recipient_email": draft.recipient_email, "delivery_mode": result.delivery_mode},
    )
    return ReplyDraftResponse.model_validate(draft)
