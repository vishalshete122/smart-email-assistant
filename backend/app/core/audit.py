"""Structured audit logging that never records credentials, tokens, OAuth codes, or raw email bodies."""

import logging
import re
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.database.session import run_with_sqlite_retry
from app.models.audit_log import AuditLog

logger = logging.getLogger(__name__)

_SENSITIVE_QUERY_RE = re.compile(
    r"([?&](?:code|state|access_token|refresh_token|id_token|token|client_secret|api_key|key)=)([^&\s\"']+)",
    re.IGNORECASE,
)
_BEARER_TOKEN_RE = re.compile(r"(Bearer\s+)([^\s\"']+)", re.IGNORECASE)
_GOOGLE_TOKEN_RE = re.compile(r"(ya29\.[A-Za-z0-9._-]+|1//[A-Za-z0-9._-]+)")


def redact_sensitive_text(text: str) -> str:
    """Scrub OAuth authorization codes, CSRF states, Bearer tokens, and Google tokens from log strings."""
    cleaned = _SENSITIVE_QUERY_RE.sub(r"\1[REDACTED]", text)
    cleaned = _BEARER_TOKEN_RE.sub(r"\1[REDACTED]", cleaned)
    cleaned = _GOOGLE_TOKEN_RE.sub("[REDACTED_TOKEN]", cleaned)
    return cleaned


class SensitiveDataLogFilter(logging.Filter):
    """Logging filter that strips OAuth codes, states, and tokens from access/HTTP/error log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_sensitive_text(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(
                redact_sensitive_text(arg) if isinstance(arg, str) else arg
                for arg in record.args
            )
        elif isinstance(record.args, dict):
            record.args = {
                k: (redact_sensitive_text(v) if isinstance(v, str) else v)
                for k, v in record.args.items()
            }
        return True


def install_sensitive_log_filters() -> None:
    """Attach SensitiveDataLogFilter once to uvicorn, httpx, and root loggers."""
    for logger_name in ("", "uvicorn.access", "uvicorn.error", "httpx", "httpcore"):
        target = logging.getLogger(logger_name)
        if not any(isinstance(f, SensitiveDataLogFilter) for f in target.filters):
            target.addFilter(SensitiveDataLogFilter())

REDACTED_KEYS = {
    "password",
    "password_hash",
    "access_token",
    "refresh_token",
    "encrypted_access_token",
    "encrypted_refresh_token",
    "token",
    "code",
    "oauth_code",
    "state",
    "secret",
    "jwt_secret",
    "api_key",
    "authorization",
    "body_html",
    "body_text",
}


def _sanitize_metadata(metadata: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not metadata:
        return {}
    cleaned: Dict[str, Any] = {}
    for key, value in metadata.items():
        if key.lower() in REDACTED_KEYS:
            cleaned[key] = "[REDACTED]"
        elif isinstance(value, str) and len(value) > 240:
            cleaned[key] = value[:237] + "..."
        else:
            cleaned[key] = value
    return cleaned


def log_audit_event(
    db: Session,
    *,
    user_id: Optional[int],
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    status: str = "success",
    details: Optional[Dict[str, Any]] = None,
) -> Optional[AuditLog]:
    """Persist a sanitized audit event in a short retried transaction without poisoning the caller session."""
    sanitized = _sanitize_metadata(details)

    def _write() -> AuditLog:
        entry = AuditLog(
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id is not None else None,
            status=status,
            details=sanitized,
        )
        db.add(entry)
        db.commit()
        db.refresh(entry)
        return entry

    try:
        return run_with_sqlite_retry(_write, db=db, operation_name=f"audit:{action}")
    except Exception as exc:
        logger.warning("Failed to persist audit event '%s': %s", action, type(exc).__name__)
        try:
            db.rollback()
        except Exception:
            pass
        return None
