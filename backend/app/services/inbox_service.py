"""Smart Inbox synchronization, pagination, conversation threads, AI classification, and prompt-injection defense.

SQLite concurrency design:
- External Gmail API and Gemini AI HTTP calls NEVER execute while a database write transaction is open.
- Inbox sync is protected by a non-blocking per-account lock (returns 409 if already syncing).
- Sync runs in 3 decoupled phases: (1) fetch from Gmail, (2) store in short retried batches,
  (3) classify outside DB transactions and persist each result in a short retried commit.
"""

import logging
import math
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import log_audit_event
from app.core.config import get_settings
from app.core.locks import acquire_account_sync_lock
from app.database.session import run_with_sqlite_retry, safe_commit
from app.integrations.ai_provider import AIProviderError, get_ai_provider
from app.integrations.email_provider import (
    EmailProviderPermissionError,
    FetchedEmail,
    GmailEmailProvider,
    get_email_provider,
)
from app.models.email_account import EmailAccount
from app.models.inbox import EmailThread, InboxMessage
from app.models.user import User
from app.schemas.inbox import (
    InboxClassifyRequest,
    InboxListResponse,
    InboxMessageResponse,
    InboxSyncRequest,
    InboxSyncResponse,
    InboxUpdateRequest,
    ThreadConversationResponse,
)
from app.services.email_account_service import get_active_account, get_valid_access_token
from app.services.followup_service import check_replies_and_update_status
from app.utils.sanitize import detect_security_flags, sanitize_email_html

logger = logging.getLogger(__name__)

STORAGE_BATCH_SIZE = 10


def _end_read_transaction(db: Session) -> None:
    """Release any implicit SQLAlchemy read snapshot before starting external network I/O."""
    try:
        db.rollback()
    except Exception:
        pass


def list_inbox_messages(
    db: Session,
    user: User,
    *,
    category: Optional[str] = None,
    search: Optional[str] = None,
    include_archived: bool = False,
    important_only: bool = False,
    page: int = 1,
    page_size: int = 25,
) -> InboxListResponse:
    settings = get_settings()
    base_q = db.query(InboxMessage).filter(InboxMessage.user_id == user.id)
    if not settings.effective_allow_mock_mode:
        base_q = base_q.filter(InboxMessage.is_demo.is_(False))
    if not include_archived:
        base_q = base_q.filter(InboxMessage.is_archived.is_(False))

    all_visible = base_q.all()
    category_counts: Dict[str, int] = {
        "IMPORTANT": 0,
        "NORMAL": 0,
        "LOW_PRIORITY": 0,
        "SUSPICIOUS": 0,
    }
    has_demo = False
    for m in all_visible:
        category_counts[m.category] = category_counts.get(m.category, 0) + 1
        if m.is_demo:
            has_demo = True

    filtered_q = base_q
    if category and category.upper() in category_counts:
        filtered_q = filtered_q.filter(InboxMessage.category == category.upper())
    if important_only:
        filtered_q = filtered_q.filter(InboxMessage.is_important.is_(True))
    if search and search.strip():
        like = f"%{search.strip()}%"
        filtered_q = filtered_q.filter(
            (InboxMessage.subject.ilike(like))
            | (InboxMessage.sender_name.ilike(like))
            | (InboxMessage.sender_email.ilike(like))
            | (InboxMessage.body_text.ilike(like))
            | (InboxMessage.ai_summary.ilike(like))
        )

    total = filtered_q.count()
    safe_page = max(1, page)
    safe_size = max(1, min(page_size, 100))
    total_pages = max(1, math.ceil(total / safe_size))
    offset = (safe_page - 1) * safe_size

    items = (
        filtered_q.order_by(InboxMessage.received_at.desc())
        .offset(offset)
        .limit(safe_size)
        .all()
    )
    return InboxListResponse(
        items=[InboxMessageResponse.model_validate(m) for m in items],
        total=total,
        page=safe_page,
        page_size=safe_size,
        total_pages=total_pages,
        category_counts=category_counts,
        has_demo_data=has_demo,
    )


def get_inbox_message(db: Session, user: User, message_id: int) -> InboxMessageResponse:
    msg = (
        db.query(InboxMessage)
        .filter(InboxMessage.id == message_id, InboxMessage.user_id == user.id)
        .first()
    )
    if not msg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inbox message not found.")
    return InboxMessageResponse.model_validate(msg)


def get_thread_conversation(
    db: Session,
    user: User,
    thread_id: int,
    refresh_from_provider: bool = False,
) -> ThreadConversationResponse:
    thread = (
        db.query(EmailThread)
        .filter(EmailThread.id == thread_id, EmailThread.user_id == user.id)
        .first()
    )
    if not thread:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation thread not found.")

    thread_db_id = thread.id
    provider_thread_id = thread.provider_thread_id
    thread_subject = thread.subject
    email_account_id = thread.email_account_id

    if refresh_from_provider:
        account = (
            db.query(EmailAccount)
            .filter(
                EmailAccount.id == email_account_id,
                EmailAccount.user_id == user.id,
                EmailAccount.is_active.is_(True),
            )
            .first()
        )
        if account and account.provider == "gmail" and not account.is_mock:
            account_email = account.email_address
            try:
                access_token = get_valid_access_token(db, account)
                # Release read transaction BEFORE making external Gmail API call
                _end_read_transaction(db)
                if access_token:
                    provider = GmailEmailProvider()
                    fetched = provider.fetch_thread_messages(
                        access_token=access_token,
                        thread_id=provider_thread_id,
                    )
                    if fetched:
                        def _store_thread_items() -> None:
                            fetched_ids = [item.provider_message_id for item in fetched]
                            existing_ids = {
                                row[0]
                                for row in db.query(InboxMessage.provider_message_id)
                                .filter(
                                    InboxMessage.email_account_id == email_account_id,
                                    InboxMessage.provider_message_id.in_(fetched_ids),
                                )
                                .all()
                            }
                            added = False
                            for item in fetched:
                                if item.provider_message_id in existing_ids:
                                    continue
                                flags = detect_security_flags(item.subject, item.sender_email, item.body_text)
                                db.add(
                                    InboxMessage(
                                        user_id=user.id,
                                        email_account_id=email_account_id,
                                        thread_id=thread_db_id,
                                        provider_message_id=item.provider_message_id,
                                        provider_thread_id=item.provider_thread_id,
                                        rfc_message_id=item.rfc_message_id,
                                        sender_name=item.sender_name,
                                        sender_email=item.sender_email.lower(),
                                        recipient_email=item.recipient_email or account_email,
                                        subject=item.subject,
                                        snippet=item.snippet,
                                        body_text=item.body_text,
                                        body_html_sanitized=sanitize_email_html(item.body_html),
                                        received_at=item.received_at,
                                        direction=item.direction,
                                        category="SUSPICIOUS" if flags else "NORMAL",
                                        priority_score=95 if flags else 50,
                                        ai_summary="",
                                        classification_reason=(
                                            "Security scan applied." if flags else "Synced in thread view."
                                        ),
                                        security_flags=flags,
                                        is_demo=False,
                                    )
                                )
                                existing_ids.add(item.provider_message_id)
                                added = True
                            if added:
                                try:
                                    db.commit()
                                except IntegrityError:
                                    db.rollback()
                            else:
                                _end_read_transaction(db)

                        run_with_sqlite_retry(_store_thread_items, db=db, operation_name="thread_refresh_store")
            except Exception as exc:
                logger.info("Non-fatal thread refresh skipped (%s)", type(exc).__name__)
                _end_read_transaction(db)

    messages = (
        db.query(InboxMessage)
        .filter(InboxMessage.thread_id == thread_db_id, InboxMessage.user_id == user.id)
        .order_by(InboxMessage.received_at.asc())
        .all()
    )
    return ThreadConversationResponse(
        thread_id=thread_db_id,
        provider_thread_id=provider_thread_id,
        subject=thread_subject,
        messages=[InboxMessageResponse.model_validate(m) for m in messages],
    )


def update_inbox_message(
    db: Session, user: User, message_id: int, payload: InboxUpdateRequest
) -> InboxMessageResponse:
    def _update() -> InboxMessageResponse:
        msg = (
            db.query(InboxMessage)
            .filter(InboxMessage.id == message_id, InboxMessage.user_id == user.id)
            .first()
        )
        if not msg:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inbox message not found.")

        if payload.is_read is not None:
            msg.is_read = payload.is_read
        if payload.is_important is not None:
            msg.is_important = payload.is_important
        if payload.is_archived is not None:
            msg.is_archived = payload.is_archived

        db.commit()
        db.refresh(msg)
        return InboxMessageResponse.model_validate(msg)

    return run_with_sqlite_retry(_update, db=db, operation_name="inbox_update_message")


def _store_fetched_batch(
    db: Session,
    *,
    user_id: int,
    account_id: int,
    account_email: str,
    account_is_mock: bool,
    batch: List[FetchedEmail],
) -> Tuple[List[Tuple[int, str, str, str, str, List[str]]], int]:
    """Persist a small batch of fetched messages in one short atomic transaction (NO network calls inside)."""
    if not batch:
        return [], 0

    def _write_batch() -> Tuple[List[Tuple[int, str, str, str, str, List[str]]], int]:
        msg_ids = [item.provider_message_id for item in batch]
        existing_msg_ids = {
            row[0]
            for row in db.query(InboxMessage.provider_message_id)
            .filter(
                InboxMessage.email_account_id == account_id,
                InboxMessage.provider_message_id.in_(msg_ids),
            )
            .all()
        }

        thread_ids = list({item.provider_thread_id for item in batch if item.provider_thread_id})
        existing_threads = {
            t.provider_thread_id: t
            for t in db.query(EmailThread)
            .filter(
                EmailThread.email_account_id == account_id,
                EmailThread.provider_thread_id.in_(thread_ids),
            )
            .all()
        } if thread_ids else {}

        created_records: List[InboxMessage] = []
        duplicates_skipped = 0

        for item in batch:
            if item.provider_message_id in existing_msg_ids:
                duplicates_skipped += 1
                continue

            thread = existing_threads.get(item.provider_thread_id)
            if not thread:
                thread = EmailThread(
                    user_id=user_id,
                    email_account_id=account_id,
                    provider_thread_id=item.provider_thread_id,
                    subject=item.subject,
                    last_message_at=item.received_at,
                )
                db.add(thread)
                db.flush()
                existing_threads[item.provider_thread_id] = thread
            else:
                thread_last = thread.last_message_at
                if thread_last.tzinfo is None:
                    thread_last = thread_last.replace(tzinfo=timezone.utc)
                if item.received_at > thread_last:
                    thread.last_message_at = item.received_at

            security_flags = detect_security_flags(item.subject, item.sender_email, item.body_text)
            category = "SUSPICIOUS" if security_flags else "NORMAL"
            priority_score = 92 if security_flags else 50
            reason = (
                f"Deterministic security scan flagged: {', '.join(security_flags)}."
                if security_flags
                else "Awaiting AI classification (configure GEMINI_API_KEY and click Classify)."
            )

            msg = InboxMessage(
                user_id=user_id,
                email_account_id=account_id,
                thread_id=thread.id,
                provider_message_id=item.provider_message_id,
                provider_thread_id=item.provider_thread_id,
                rfc_message_id=item.rfc_message_id,
                sender_name=item.sender_name,
                sender_email=item.sender_email.lower(),
                recipient_email=item.recipient_email or account_email,
                subject=item.subject,
                snippet=item.snippet,
                body_text=item.body_text,
                body_html_sanitized=sanitize_email_html(item.body_html),
                received_at=item.received_at,
                direction=item.direction,
                category=category,
                priority_score=priority_score,
                ai_summary="",
                classification_reason=reason,
                security_flags=security_flags,
                is_important=(category == "IMPORTANT"),
                is_demo=item.is_demo or account_is_mock,
            )
            db.add(msg)
            existing_msg_ids.add(item.provider_message_id)
            created_records.append(msg)

        if created_records:
            try:
                db.commit()
            except IntegrityError:
                # Fallback to per-item upsert if a rare concurrent writer inserted a duplicate
                db.rollback()
                return _store_fetched_individually(
                    db,
                    user_id=user_id,
                    account_id=account_id,
                    account_email=account_email,
                    account_is_mock=account_is_mock,
                    batch=batch,
                )
        else:
            _end_read_transaction(db)

        snapshots = [
            (m.id, m.subject, m.sender_name, m.sender_email, m.body_text, list(m.security_flags or []))
            for m in created_records
        ]
        return snapshots, duplicates_skipped

    return run_with_sqlite_retry(_write_batch, db=db, operation_name="inbox_store_batch")


def _store_fetched_individually(
    db: Session,
    *,
    user_id: int,
    account_id: int,
    account_email: str,
    account_is_mock: bool,
    batch: List[FetchedEmail],
) -> Tuple[List[Tuple[int, str, str, str, str, List[str]]], int]:
    """Per-message fallback when a batch encounters an IntegrityError duplicate race."""
    snapshots: List[Tuple[int, str, str, str, str, List[str]]] = []
    duplicates = 0
    for item in batch:
        try:
            exists = (
                db.query(InboxMessage.id)
                .filter(
                    InboxMessage.email_account_id == account_id,
                    InboxMessage.provider_message_id == item.provider_message_id,
                )
                .first()
            )
            if exists:
                duplicates += 1
                _end_read_transaction(db)
                continue

            thread = (
                db.query(EmailThread)
                .filter(
                    EmailThread.email_account_id == account_id,
                    EmailThread.provider_thread_id == item.provider_thread_id,
                )
                .first()
            )
            if not thread:
                thread = EmailThread(
                    user_id=user_id,
                    email_account_id=account_id,
                    provider_thread_id=item.provider_thread_id,
                    subject=item.subject,
                    last_message_at=item.received_at,
                )
                db.add(thread)
                db.flush()

            security_flags = detect_security_flags(item.subject, item.sender_email, item.body_text)
            category = "SUSPICIOUS" if security_flags else "NORMAL"
            msg = InboxMessage(
                user_id=user_id,
                email_account_id=account_id,
                thread_id=thread.id,
                provider_message_id=item.provider_message_id,
                provider_thread_id=item.provider_thread_id,
                rfc_message_id=item.rfc_message_id,
                sender_name=item.sender_name,
                sender_email=item.sender_email.lower(),
                recipient_email=item.recipient_email or account_email,
                subject=item.subject,
                snippet=item.snippet,
                body_text=item.body_text,
                body_html_sanitized=sanitize_email_html(item.body_html),
                received_at=item.received_at,
                direction=item.direction,
                category=category,
                priority_score=92 if security_flags else 50,
                ai_summary="",
                classification_reason=(
                    f"Deterministic security scan flagged: {', '.join(security_flags)}."
                    if security_flags
                    else "Awaiting AI classification (configure GEMINI_API_KEY and click Classify)."
                ),
                security_flags=security_flags,
                is_important=(category == "IMPORTANT"),
                is_demo=item.is_demo or account_is_mock,
            )
            db.add(msg)
            db.commit()
            snapshots.append((msg.id, msg.subject, msg.sender_name, msg.sender_email, msg.body_text, security_flags))
        except IntegrityError:
            db.rollback()
            duplicates += 1
    return snapshots, duplicates


def _apply_classification_update(
    db: Session,
    *,
    user_id: int,
    message_id: int,
    category: str,
    priority_score: int,
    ai_summary: str,
    reason: str,
    security_flags: List[str],
) -> Optional[InboxMessage]:
    """Persist a single AI classification result in a fast retried transaction."""
    def _write() -> Optional[InboxMessage]:
        msg = (
            db.query(InboxMessage)
            .filter(InboxMessage.id == message_id, InboxMessage.user_id == user_id)
            .first()
        )
        if not msg:
            _end_read_transaction(db)
            return None
        msg.category = category
        msg.priority_score = priority_score
        msg.ai_summary = ai_summary
        msg.classification_reason = reason
        msg.security_flags = security_flags
        if category == "IMPORTANT":
            msg.is_important = True
        db.commit()
        db.refresh(msg)
        return msg

    return run_with_sqlite_retry(_write, db=db, operation_name="inbox_save_classification")


def sync_inbox_for_account(
    db: Session,
    user: User,
    payload: InboxSyncRequest,
) -> InboxSyncResponse:
    account = get_active_account(db, user, payload.email_account_id)
    if not account:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active Gmail account connected. Connect your Gmail account in Settings first.",
        )

    account_id = account.id
    account_provider = account.provider
    account_email = account.email_address
    account_is_mock = account.is_mock
    user_id = user.id

    with acquire_account_sync_lock(account_id) as acquired:
        if not acquired:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Inbox synchronization is already in progress for this account. Please wait for it to finish.",
            )

        # ------------------------------------------------------------------
        # PHASE 1: Prepare token, release DB transaction, fetch from Gmail
        # ------------------------------------------------------------------
        provider = get_email_provider(account_provider)
        access_token = get_valid_access_token(db, account)
        _end_read_transaction(db)

        try:
            fetch_result = provider.fetch_messages(
                access_token=access_token,
                max_results=payload.max_results,
                page_token=payload.page_token,
                query=payload.query,
            )
        except EmailProviderPermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
        except NotImplementedError as exc:
            raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail=str(exc))
        except Exception as exc:
            logger.warning("Inbox provider fetch failed for account_id=%s: %s", account_id, type(exc).__name__)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Failed to synchronize inbox from {account_provider} ({type(exc).__name__}).",
            )

        # ------------------------------------------------------------------
        # PHASE 2: Store fetched emails in short atomic batches (no AI I/O)
        # ------------------------------------------------------------------
        stored_snapshots: List[Tuple[int, str, str, str, str, List[str]]] = []
        duplicates_skipped = 0
        messages = fetch_result.messages

        for idx in range(0, len(messages), STORAGE_BATCH_SIZE):
            batch = messages[idx : idx + STORAGE_BATCH_SIZE]
            batch_snaps, batch_dups = _store_fetched_batch(
                db,
                user_id=user_id,
                account_id=account_id,
                account_email=account_email,
                account_is_mock=account_is_mock,
                batch=batch,
            )
            stored_snapshots.extend(batch_snaps)
            duplicates_skipped += batch_dups

        synced_count = len(stored_snapshots)

        # Record last_synced_at in a tiny dedicated transaction
        def _mark_synced() -> None:
            acct = db.query(EmailAccount).filter(EmailAccount.id == account_id).first()
            if acct:
                acct.last_synced_at = datetime.now(timezone.utc)
                db.commit()
            else:
                _end_read_transaction(db)

        run_with_sqlite_retry(_mark_synced, db=db, operation_name="inbox_mark_last_synced")

        # ------------------------------------------------------------------
        # PHASE 3: Classify via Gemini OUTSIDE any DB transaction, commit per item
        # ------------------------------------------------------------------
        ai_provider = None
        ai_warning: Optional[str] = None
        ai_skipped = False
        classified_count = 0

        if stored_snapshots:
            try:
                ai_provider = get_ai_provider()
            except AIProviderError as exc:
                ai_skipped = True
                ai_warning = exc.message

            if ai_provider is not None and not ai_skipped:
                for msg_id, subject, sender_name, sender_email, body_text, base_flags in stored_snapshots:
                    # Guarantee no transaction is open during the Gemini network call
                    _end_read_transaction(db)
                    try:
                        classification = ai_provider.classify_email(
                            subject=subject,
                            sender_name=sender_name,
                            sender_email=sender_email,
                            body_text=body_text,
                        )
                    except AIProviderError as exc:
                        ai_skipped = True
                        ai_warning = exc.message
                        break

                    merged_flags = sorted(set(base_flags + classification.security_flags))
                    final_category = "SUSPICIOUS" if merged_flags else classification.category
                    final_priority = max(classification.priority_score, 92) if merged_flags else classification.priority_score

                    _apply_classification_update(
                        db,
                        user_id=user_id,
                        message_id=msg_id,
                        category=final_category,
                        priority_score=final_priority,
                        ai_summary=classification.summary,
                        reason=classification.reason,
                        security_flags=merged_flags,
                    )
                    classified_count += 1

        # ------------------------------------------------------------------
        # PHASE 4: Post-sync reply/bounce detection & audit trail
        # ------------------------------------------------------------------
        check_replies_and_update_status(db, user)

        log_audit_event(
            db,
            user_id=user_id,
            action="inbox.synced",
            resource_type="email_account",
            resource_id=str(account_id),
            details={
                "provider": account_provider,
                "synced_count": synced_count,
                "duplicates_skipped": duplicates_skipped,
                "classified_count": classified_count,
                "ai_skipped": ai_skipped,
            },
        )

        delivery_mode = "mock_local" if account_is_mock else f"{account_provider}_live"
        base_msg = (
            f"Synced {synced_count} new message(s) ({duplicates_skipped} duplicate(s) skipped) "
            f"from {account_email} [{delivery_mode}]."
        )
        if ai_warning:
            base_msg += f" Note: {ai_warning}"

        return InboxSyncResponse(
            synced_count=synced_count,
            duplicates_skipped=duplicates_skipped,
            classified_count=classified_count,
            account_email=account_email,
            delivery_mode=delivery_mode,
            next_page_token=fetch_result.next_page_token,
            ai_classification_skipped=ai_skipped,
            ai_warning=ai_warning,
            message=base_msg,
        )


def classify_inbox_messages(
    db: Session, user: User, payload: InboxClassifyRequest
) -> List[InboxMessageResponse]:
    settings = get_settings()
    query = db.query(InboxMessage).filter(InboxMessage.user_id == user.id)
    if not settings.effective_allow_mock_mode:
        query = query.filter(InboxMessage.is_demo.is_(False))
    if payload.message_ids:
        query = query.filter(InboxMessage.id.in_(payload.message_ids))
    elif not payload.reclassify_all:
        query = query.filter(InboxMessage.is_archived.is_(False))

    rows = query.order_by(InboxMessage.received_at.desc()).limit(30).all()
    if not rows:
        return []

    # Snapshot plain values and release DB read transaction BEFORE calling Gemini API
    snapshots = [
        (m.id, m.subject, m.sender_name, m.sender_email, m.body_text, list(m.security_flags or []))
        for m in rows
    ]
    user_id = user.id
    _end_read_transaction(db)

    # Strictly uses configured real AI provider; raises AIProviderError if unconfigured or failing
    ai = get_ai_provider()
    updated_responses: List[InboxMessageResponse] = []

    for msg_id, subject, sender_name, sender_email, body_text, base_flags in snapshots:
        _end_read_transaction(db)
        result = ai.classify_email(
            subject=subject,
            sender_name=sender_name,
            sender_email=sender_email,
            body_text=body_text,
        )
        merged_flags = sorted(set(base_flags + result.security_flags))
        final_category = "SUSPICIOUS" if merged_flags else result.category
        final_priority = max(result.priority_score, 92) if merged_flags else result.priority_score

        saved = _apply_classification_update(
            db,
            user_id=user_id,
            message_id=msg_id,
            category=final_category,
            priority_score=final_priority,
            ai_summary=result.summary,
            reason=result.reason,
            security_flags=merged_flags,
        )
        if saved is not None:
            updated_responses.append(InboxMessageResponse.model_validate(saved))

    log_audit_event(
        db,
        user_id=user_id,
        action="inbox.classified",
        resource_type="inbox",
        details={"classified_count": len(updated_responses), "provider": ai.provider_name},
    )
    return updated_responses
