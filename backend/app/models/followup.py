"""Email follow-up tracker ORM model."""

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class FollowUp(Base):
    __tablename__ = "follow_ups"
    __table_args__ = (Index("ix_followups_user_status_due", "user_id", "status", "due_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    outreach_email_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("outreach_emails.id", ondelete="SET NULL"), nullable=True, index=True
    )
    inbox_message_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("inbox_messages.id", ondelete="SET NULL"), nullable=True
    )
    provider_thread_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    recipient_name: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    recipient_email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    company_name: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    original_subject: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    interval_days: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    attempt_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    suggested_subject: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    suggested_body: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # pending | overdue | approved | sent | cancelled_reply_received | suppressed | cancelled
    status: Mapped[str] = mapped_column(String(40), default="pending", nullable=False, index=True)
    auto_send_permitted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    approved_by_user: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancellation_reason: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
