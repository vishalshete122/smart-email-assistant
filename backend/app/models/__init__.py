"""SQLAlchemy ORM models for Smart Email Assistant."""

from app.models.audit_log import AuditLog
from app.models.campaign import Campaign, OutreachEmail
from app.models.company import Company, Contact, SuppressedRecipient
from app.models.email_account import EmailAccount
from app.models.followup import FollowUp
from app.models.inbox import EmailThread, InboxMessage
from app.models.reply import ReplyDraft
from app.models.user import User, UserProfile

__all__ = [
    "AuditLog",
    "Campaign",
    "Company",
    "Contact",
    "EmailAccount",
    "EmailThread",
    "FollowUp",
    "InboxMessage",
    "OutreachEmail",
    "ReplyDraft",
    "SuppressedRecipient",
    "User",
    "UserProfile",
]
