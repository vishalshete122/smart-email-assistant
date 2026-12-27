"""Database table initialization and safe non-destructive column migrations."""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from app.database.session import Base, enable_sqlite_wal_mode, engine
# Ensure all models are imported so SQLAlchemy registers metadata before create_all
from app.models import (  # noqa: F401
    audit_log,
    campaign,
    company,
    email_account,
    followup,
    inbox,
    reply,
    user,
)


def _apply_safe_migrations(bind_engine: Engine) -> None:
    """Add newly introduced columns to existing tables without dropping or altering user data."""
    inspector = inspect(bind_engine)
    existing_tables = set(inspector.get_table_names())

    if "inbox_messages" in existing_tables:
        cols = {c["name"] for c in inspector.get_columns("inbox_messages")}
        if "rfc_message_id" not in cols:
            with bind_engine.begin() as conn:
                conn.execute(text("ALTER TABLE inbox_messages ADD COLUMN rfc_message_id VARCHAR(500) DEFAULT '' NOT NULL"))


def init_db(bind_engine: Engine = engine) -> None:
    """Enable SQLite WAL mode (when file-backed), create missing tables, and apply safe schema updates."""
    enable_sqlite_wal_mode(bind_engine)
    Base.metadata.create_all(bind=bind_engine)
    _apply_safe_migrations(bind_engine)
