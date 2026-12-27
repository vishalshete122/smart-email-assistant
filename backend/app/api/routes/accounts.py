"""Connected email accounts (Real Gmail OAuth 2.0, Microsoft Graph status, opt-in Dev Mock)."""

import logging
from typing import List, Optional
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.database.session import get_db, is_sqlite_lock_error
from app.models.user import User
from app.schemas.email_account import (
    EmailAccountResponse,
    GmailAuthUrlResponse,
    MockAccountConnectRequest,
    ProviderCapabilitiesResponse,
)
from app.schemas.inbox import InboxSyncRequest
from app.services.email_account_service import (
    connect_mock_account,
    create_gmail_auth_url,
    disconnect_account,
    get_provider_capabilities,
    handle_gmail_oauth_callback,
    list_accounts,
    serialize_account,
)
from app.services.inbox_service import sync_inbox_for_account

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/accounts", tags=["Email Accounts"])


@router.get("", response_model=List[EmailAccountResponse])
def get_connected_accounts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_accounts(db, current_user)


@router.get("/capabilities", response_model=ProviderCapabilitiesResponse)
def provider_capabilities(_current_user: User = Depends(get_current_user)):
    return get_provider_capabilities()


@router.post("/mock/connect", response_model=EmailAccountResponse)
def connect_mock_mailbox(
    payload: MockAccountConnectRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = connect_mock_account(db, current_user, payload)
    if payload.seed_sample_emails:
        sync_inbox_for_account(db, current_user, InboxSyncRequest(email_account_id=account.id, max_results=25))
    return serialize_account(account)


@router.get("/gmail/auth-url", response_model=GmailAuthUrlResponse)
def get_gmail_oauth_url(
    include_send_scope: bool = Query(default=False),
    login_hint: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
):
    return create_gmail_auth_url(current_user, include_send_scope=include_send_scope, login_hint=login_hint)


@router.get("/gmail/callback")
def gmail_oauth_callback(
    request: Request,
    code: Optional[str] = Query(default=None),
    state: Optional[str] = Query(default=None),
    error: Optional[str] = Query(default=None),
    response_format: Optional[str] = Query(default=None, alias="format"),
    db: Session = Depends(get_db),
):
    """Handles Google OAuth 2.0 redirect callback safely without logging OAuth codes, tokens, or SQL params."""
    settings = get_settings()
    wants_json = response_format == "json" or "application/json" in (request.headers.get("accept") or "")
    frontend_base = settings.frontend_url.rstrip("/")

    def _error_response(status_code: int, message: str):
        if wants_json:
            raise HTTPException(status_code=status_code, detail=message)
        return RedirectResponse(url=f"{frontend_base}/?{urlencode({'gmail_oauth': 'error', 'message': message})}")

    if error:
        return _error_response(400, f"Google OAuth authorization was cancelled or denied ({error}).")

    if not code or not state:
        return _error_response(400, "Missing OAuth authorization code or state parameter.")

    try:
        account = handle_gmail_oauth_callback(db, code=code, state=state)
    except HTTPException as exc:
        return _error_response(exc.status_code, str(exc.detail))
    except OperationalError as exc:
        try:
            db.rollback()
        except Exception:
            pass
        # Log ONLY exception class—NEVER raw SQLAlchemy error text or parameters
        logger.error("Gmail OAuth callback DB operational error (%s)", type(exc).__name__)
        if is_sqlite_lock_error(exc):
            return _error_response(
                503,
                "Your database was temporarily busy while saving Gmail credentials. Please wait a moment and click Connect Gmail Account again.",
            )
        return _error_response(500, "A database error occurred while saving your Gmail connection. Please try again.")
    except SQLAlchemyError as exc:
        try:
            db.rollback()
        except Exception:
            pass
        logger.error("Gmail OAuth callback SQLAlchemy error (%s)", type(exc).__name__)
        return _error_response(500, "Unable to save Gmail account connection due to a database error. Please retry.")
    except Exception as exc:
        try:
            db.rollback()
        except Exception:
            pass
        logger.error("Unexpected error in Gmail OAuth callback (%s)", type(exc).__name__)
        return _error_response(500, "An unexpected error occurred while connecting Gmail. Please try again.")

    if wants_json:
        return account

    return RedirectResponse(
        url=f"{frontend_base}/?{urlencode({'gmail_oauth': 'success', 'email': account.email_address, 'send_enabled': str(account.has_send_scope).lower()})}"
    )


@router.delete("/{account_id}")
def remove_connected_account(
    account_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return disconnect_account(db, current_user, account_id)
