"""Dashboard metrics, analytics aggregations, and audit trail queries (excludes demo records in real mode)."""

from datetime import datetime, timedelta, timezone
from typing import Dict, List

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.integrations.ai_provider import get_ai_status
from app.integrations.email_provider import GMAIL_SEND_SCOPE
from app.models.audit_log import AuditLog
from app.models.campaign import OutreachEmail
from app.models.email_account import EmailAccount
from app.models.followup import FollowUp
from app.models.inbox import InboxMessage
from app.models.reply import ReplyDraft
from app.models.user import User
from app.schemas.dashboard import (
    ActivityPoint,
    AnalyticsResponse,
    AuditLogResponse,
    CategoryBreakdown,
    ConnectedAccountSummary,
    DashboardStatsResponse,
    RecentActivityItem,
)
from app.services.followup_service import check_replies_and_update_status


def _ensure_aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _build_7day_series(
    outreach_emails: List[OutreachEmail],
    reply_drafts: List[ReplyDraft],
    inbox_messages: List[InboxMessage],
    followups: List[FollowUp],
) -> List[ActivityPoint]:
    now = datetime.now(timezone.utc)
    buckets: Dict[str, Dict[str, int]] = {}
    ordered_keys: List[str] = []
    for offset in range(6, -1, -1):
        day = (now - timedelta(days=offset)).strftime("%Y-%m-%d")
        ordered_keys.append(day)
        buckets[day] = {"sent": 0, "replies": 0, "followups": 0}

    for e in outreach_emails:
        if e.status == "sent" and e.sent_at:
            key = _ensure_aware(e.sent_at).strftime("%Y-%m-%d")
            if key in buckets:
                buckets[key]["sent"] += 1
    for r in reply_drafts:
        if r.status == "sent" and r.sent_at:
            key = _ensure_aware(r.sent_at).strftime("%Y-%m-%d")
            if key in buckets:
                buckets[key]["sent"] += 1
    for m in inbox_messages:
        if m.direction == "inbound":
            key = _ensure_aware(m.received_at).strftime("%Y-%m-%d")
            if key in buckets:
                buckets[key]["replies"] += 1
    for f in followups:
        if f.status == "sent" and f.sent_at:
            key = _ensure_aware(f.sent_at).strftime("%Y-%m-%d")
            if key in buckets:
                buckets[key]["followups"] += 1

    return [
        ActivityPoint(
            date=k[5:],
            sent=buckets[k]["sent"],
            replies=buckets[k]["replies"],
            followups=buckets[k]["followups"],
        )
        for k in ordered_keys
    ]


def _load_scoped_records(db: Session, user: User, *, include_archived_inbox: bool = False):
    settings = get_settings()
    allow_mock = settings.effective_allow_mock_mode

    raw_outreach = db.query(OutreachEmail).filter(OutreachEmail.user_id == user.id).all()
    raw_replies = db.query(ReplyDraft).filter(ReplyDraft.user_id == user.id).all()
    inbox_q = db.query(InboxMessage).filter(InboxMessage.user_id == user.id)
    if not include_archived_inbox:
        inbox_q = inbox_q.filter(InboxMessage.is_archived.is_(False))
    raw_inbox = inbox_q.all()
    raw_followups = db.query(FollowUp).filter(FollowUp.user_id == user.id).all()
    raw_accounts = (
        db.query(EmailAccount)
        .filter(EmailAccount.user_id == user.id, EmailAccount.is_active.is_(True))
        .all()
    )

    if allow_mock:
        return raw_outreach, raw_replies, raw_inbox, raw_followups, raw_accounts, 0

    # Production real mode: strictly exclude any demo/mock records without deleting genuine user data
    outreach = [e for e in raw_outreach if not e.is_demo]
    replies = [r for r in raw_replies if not r.is_demo]
    inbox = [m for m in raw_inbox if not m.is_demo]
    followups = [f for f in raw_followups if not f.is_demo]
    accounts = [a for a in raw_accounts if not a.is_mock]
    excluded = (
        (len(raw_outreach) - len(outreach))
        + (len(raw_replies) - len(replies))
        + (len(raw_inbox) - len(inbox))
        + (len(raw_followups) - len(followups))
        + (len(raw_accounts) - len(accounts))
    )
    return outreach, replies, inbox, followups, accounts, excluded


def get_dashboard_stats(db: Session, user: User) -> DashboardStatsResponse:
    check_replies_and_update_status(db, user)
    settings = get_settings()

    outreach, replies, inbox, followups, accounts, excluded = _load_scoped_records(
        db, user, include_archived_inbox=False
    )

    sent_outreach = [e for e in outreach if e.status == "sent"]
    sent_replies = [r for r in replies if r.status == "sent"]
    sent_followups = [f for f in followups if f.status == "sent"]

    all_sent = list(sent_outreach) + list(sent_replies) + list(sent_followups)
    demo_sent = sum(1 for item in all_sent if getattr(item, "is_demo", False))
    real_sent = len(all_sent) - demo_sent

    start_of_day = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    daily_send_used = sum(
        1 for e in sent_outreach if e.sent_at and _ensure_aware(e.sent_at) >= start_of_day
    )

    inbound_msgs = [m for m in inbox if m.direction == "inbound"]
    important_count = sum(1 for m in inbox if m.category == "IMPORTANT" or m.is_important)
    suspicious_count = sum(1 for m in inbox if m.category == "SUSPICIOUS")
    pending_followups = sum(1 for f in followups if f.status in ("pending", "overdue", "approved"))
    overdue_followups = sum(1 for f in followups if f.status == "overdue")
    replied_followups = sum(1 for f in followups if f.status == "cancelled_reply_received")
    response_rate = round((replied_followups / len(sent_outreach)) * 100, 1) if sent_outreach else 0.0

    cat_counts = {"IMPORTANT": 0, "NORMAL": 0, "LOW_PRIORITY": 0, "SUSPICIOUS": 0}
    for m in inbox:
        cat_counts[m.category] = cat_counts.get(m.category, 0) + 1

    contains_demo = (
        any(m.is_demo for m in inbox)
        or any(e.is_demo for e in outreach)
        or any(a.is_mock for a in accounts)
    )

    recent: List[RecentActivityItem] = []
    for e in sorted(outreach, key=lambda x: _ensure_aware(x.updated_at), reverse=True)[:5]:
        recent.append(
            RecentActivityItem(
                id=f"outreach-{e.id}",
                type="outreach",
                title=e.subject,
                subtitle=f"To {e.recipient_email} ({e.company_name})",
                status=e.status,
                timestamp=_ensure_aware(e.updated_at),
                is_demo=e.is_demo,
            )
        )
    for m in sorted(inbox, key=lambda x: _ensure_aware(x.received_at), reverse=True)[:5]:
        recent.append(
            RecentActivityItem(
                id=f"inbox-{m.id}",
                type="inbox",
                title=m.subject,
                subtitle=f"From {m.sender_name or m.sender_email}",
                status=m.category,
                timestamp=_ensure_aware(m.received_at),
                is_demo=m.is_demo,
            )
        )
    for r in sorted(replies, key=lambda x: _ensure_aware(x.updated_at), reverse=True)[:4]:
        recent.append(
            RecentActivityItem(
                id=f"reply-{r.id}",
                type="reply",
                title=r.subject,
                subtitle=f"Reply to {r.recipient_email} ({r.tone})",
                status=r.status,
                timestamp=_ensure_aware(r.updated_at),
                is_demo=r.is_demo,
            )
        )
    recent.sort(key=lambda x: x.timestamp, reverse=True)

    live_gmail = [a for a in accounts if a.provider == "gmail" and not a.is_mock]
    if live_gmail:
        email_mode = "gmail_live"
        gmail_sync_status = (
            f"synced_{live_gmail[0].last_synced_at.isoformat()}"
            if live_gmail[0].last_synced_at
            else "connected_not_synced"
        )
    elif any(a.is_mock for a in accounts):
        email_mode = "mock_dev"
        gmail_sync_status = "mock_dev_mode"
    elif settings.has_gmail_oauth:
        email_mode = "gmail_oauth_ready"
        gmail_sync_status = "not_connected"
    else:
        email_mode = "gmail_unconfigured"
        gmail_sync_status = "oauth_not_configured"

    ai_status = get_ai_status()

    return DashboardStatsResponse(
        total_emails_sent=len(all_sent),
        real_emails_sent=real_sent,
        demo_emails_sent=demo_sent,
        total_replies_received=len(inbound_msgs),
        pending_followups=pending_followups,
        overdue_followups=overdue_followups,
        important_inbox_emails=important_count,
        suspicious_inbox_emails=suspicious_count,
        outreach_response_rate_pct=response_rate,
        daily_send_used=daily_send_used,
        daily_send_limit=user.daily_send_limit,
        contains_demo_data=contains_demo,
        excluded_demo_records=excluded,
        ai_mode=ai_status["mode"],
        ai_model=ai_status["model"],
        ai_status_message=ai_status["message"],
        email_mode=email_mode,
        gmail_sync_status=gmail_sync_status,
        allow_mock_mode=settings.effective_allow_mock_mode,
        outreach_activity=_build_7day_series(outreach, replies, inbox, followups),
        inbox_categories=[CategoryBreakdown(category=k, count=v) for k, v in cat_counts.items()],
        recent_activity=recent[:10],
        connected_accounts=[
            ConnectedAccountSummary(
                id=a.id,
                provider=a.provider,
                email_address=a.email_address,
                is_mock=a.is_mock,
                is_active=a.is_active,
                has_send_scope=(GMAIL_SEND_SCOPE in (a.scopes or "") or (a.is_mock and "mock:send" in (a.scopes or ""))),
                last_synced_at=a.last_synced_at,
            )
            for a in accounts
        ],
    )


def get_analytics(db: Session, user: User) -> AnalyticsResponse:
    check_replies_and_update_status(db, user)
    outreach, replies, inbox, followups, _accounts, excluded = _load_scoped_records(
        db, user, include_archived_inbox=True
    )

    total_drafts = len(outreach)
    approved_or_sent = sum(1 for e in outreach if e.approved_by_user or e.status == "sent")
    sent_count = sum(1 for e in outreach if e.status == "sent")
    replied_followups = sum(1 for f in followups if f.status == "cancelled_reply_received")

    cat_counts = {"IMPORTANT": 0, "NORMAL": 0, "LOW_PRIORITY": 0, "SUSPICIOUS": 0}
    for m in inbox:
        cat_counts[m.category] = cat_counts.get(m.category, 0) + 1

    fu_states: Dict[str, int] = {}
    for f in followups:
        fu_states[f.status] = fu_states.get(f.status, 0) + 1

    approval_rate = round((approved_or_sent / total_drafts) * 100, 1) if total_drafts else 0.0
    response_rate = round((replied_followups / sent_count) * 100, 1) if sent_count else 0.0
    contains_demo = any(e.is_demo for e in outreach) or any(m.is_demo for m in inbox)

    return AnalyticsResponse(
        contains_demo_data=contains_demo,
        excluded_demo_records=excluded,
        outreach_funnel=[
            {"stage": "Drafted", "count": total_drafts},
            {"stage": "Approved", "count": approved_or_sent},
            {"stage": "Sent", "count": sent_count},
            {"stage": "Replied", "count": replied_followups},
        ],
        inbox_distribution=[CategoryBreakdown(category=k, count=v) for k, v in cat_counts.items()],
        followup_breakdown=[{"status": k, "count": v} for k, v in fu_states.items()],
        daily_activity=_build_7day_series(outreach, replies, inbox, followups),
        response_rate_pct=response_rate,
        approval_rate_pct=approval_rate,
    )


def get_audit_logs(db: Session, user: User, limit: int = 40) -> List[AuditLogResponse]:
    rows = (
        db.query(AuditLog)
        .filter(AuditLog.user_id == user.id)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
        .all()
    )
    return [AuditLogResponse.model_validate(r) for r in rows]
