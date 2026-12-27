"""Smart Inbox thread and message ORM models with deduplication constraints."""

from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class EmailThread(Base):
    __tablename__ = "email_threads"
    __table_args__ = (
        UniqueConstraint("email_account_id", "provider_thread_id", name="uq_account_provider_thread"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    email_account_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("email_accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider_thread_id: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    last_message_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    messages: Mapped[list["InboxMessage"]] = relationship(
        "InboxMessage", back_populates="thread", cascade="all, delete-orphan"
    )


class InboxMessage(Base):
    __tablename__ = "inbox_messages"
    __table_args__ = (
        # Prevents duplicate synchronization of the same provider message per connected account
        UniqueConstraint("email_account_id", "provider_message_id", name="uq_account_provider_message"),
        Index("ix_inbox_user_category_archived", "user_id", "category", "is_archived"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    email_account_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("email_accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    thread_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("email_threads.id", ondelete="SET NULL"), nullable=True, index=True
    )
    provider_message_id: Mapped[str] = mapped_column(String(255), nullable=False)
    provider_thread_id: Mapped[str] = mapped_column(String(255), default="", nullable=False, index=True)
    rfc_message_id: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    sender_name: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    sender_email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    recipient_email: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    subject: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    snippet: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    body_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    body_html_sanitized: Mapped[str] = mapped_column(Text, default="", nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    direction: Mapped[str] = mapped_column(String(20), default="inbound", nullable=False)  # inbound | outbound
    # AI classification fields: IMPORTANT | NORMAL | LOW_PRIORITY | SUSPICIOUS
    category: Mapped[str] = mapped_column(String(30), default="NORMAL", nullable=False, index=True)
    priority_score: Mapped[int] = mapped_column(Integer, default=50, nullable=False)  # 0-100
    ai_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    classification_reason: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    security_flags: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_important: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    thread: Mapped["EmailThread | None"] = relationship("EmailThread", back_populates="messages")
