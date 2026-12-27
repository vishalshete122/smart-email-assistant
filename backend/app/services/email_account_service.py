"""Connected email account management (Real Gmail OAuth 2.0, Microsoft Graph ready, opt-in Dev Mock).

SQLite concurrency & security guarantees:
- External Google OAuth HTTP requests NEVER execute while a database write transaction is open.
- Authorization code exchanges are NEVER retried (codes are single-use); only local SQLite writes retry.
- Token refreshes are serialized per account via `account_token_refresh_lock`.
- OAuth codes, access tokens, refresh tokens, and SQL parameters are NEVER logged.
"""

import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import List, Optional

import jwt
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.audit import log_audit_event
from app.core.config import get_settings
from app.core.locks import account_token_refresh_lock
from app.core.security import decrypt_secret, encrypt_secret
from app.database.session import run_with_sqlite_retry
from app.integrations.email_provider import (
    GMAIL_READONLY_SCOPE,
    GMAIL_SEND_SCOPE,
    GMAIL_USERINFO_SCOPE,
    GmailEmailProvider,
)
from app.models.email_account import EmailAccount
from app.models.user import User
from app.schemas.email_account import (
    EmailAccountResponse,
    GmailAuthUrlResponse,
    MockAccountConnectRequest,
    ProviderCapabilitiesResponse,
)

logger = logging.getLogger(__name__)


def _release_read_tx(db: Session) -> None:
    try:
        db.rollback()
    except Exception:
        pass


def serialize_account(account: EmailAccount) -> EmailAccountResponse:
    scopes_str = account.scopes or ""
    has_send = (
        (GMAIL_SEND_SCOPE in scopes_str)
        or ("https://mail.google.com" in scopes_str)
        or (account.is_mock and "mock:send" in scopes_str)
    )
    resp = EmailAccountResponse.model_validate(account)
    resp.has_send_scope = has_send
    return resp


def list_accounts(db: Session, user: User) -> List[EmailAccountResponse]:
    settings = get_settings()
    query = db.query(EmailAccount).filter(
        EmailAccount.user_id == user.id,
        EmailAccount.is_active.is_(True),
    )
    if not settings.effective_allow_mock_mode:
        query = query.filter(EmailAccount.is_mock.is_(False))
    accounts = query.order_by(EmailAccount.is_mock.asc(), EmailAccount.created_at.desc()).all()
    return [serialize_account(a) for a in accounts]


def get_provider_capabilities() -> ProviderCapabilitiesResponse:
    settings = get_settings()
    return ProviderCapabilitiesResponse(
        gmail_oauth_configured=settings.has_gmail_oauth,
        google_redirect_uri=settings.google_redirect_uri,
        microsoft_graph_configured=settings.has_microsoft_oauth,
        microsoft_graph_status=(
            "configured"
            if settings.has_microsoft_oauth
            else "architecture_ready_credentials_not_configured"
        ),
        mock_mode_available=settings.effective_allow_mock_mode,
        recommended_gmail_scopes=[GMAIL_READONLY_SCOPE, GMAIL_USERINFO_SCOPE, GMAIL_SEND_SCOPE],
    )


def connect_mock_account(db: Session, user: User, payload: MockAccountConnectRequest) -> EmailAccount:
    settings = get_settings()
    if not settings.effective_allow_mock_mode:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Mock email accounts are disabled in production mode. Connect a real Gmail account via OAuth 2.0, or set ALLOW_MOCK_MODE=true for developer testing.",
        )

    email_addr = payload.email_address.strip().lower()
    display_name = payload.display_name.strip()

    def _upsert_mock() -> EmailAccount:
        existing = (
            db.query(EmailAccount)
            .filter(
                EmailAccount.user_id == user.id,
                EmailAccount.provider == "mock",
                EmailAccount.email_address == email_addr,
            )
            .first()
        )
        if existing:
            existing.is_active = True
            existing.display_name = display_name
            db.commit()
            db.refresh(existing)
            return existing

        account = EmailAccount(
            user_id=user.id,
            provider="mock",
            email_address=email_addr,
            display_name=display_name,
            is_mock=True,
            is_active=True,
            scopes="mock:read mock:send",
        )
        db.add(account)
        db.commit()
        db.refresh(account)
        return account

    account = run_with_sqlite_retry(_upsert_mock, db=db, operation_name="mock_account_connect")

    log_audit_event(
        db,
        user_id=user.id,
        action="email_account.mock_connected",
        resource_type="email_account",
        resource_id=str(account.id),
        details={"email_address": account.email_address, "is_mock": True},
    )
    return account


def create_gmail_auth_url(
    user: User,
    include_send_scope: bool = False,
    login_hint: Optional[str] = None,
) -> GmailAuthUrlResponse:
    settings = get_settings()
    requested_scopes = [GMAIL_READONLY_SCOPE, GMAIL_USERINFO_SCOPE]
    if include_send_scope:
        requested_scopes.append(GMAIL_SEND_SCOPE)

    if not settings.has_gmail_oauth:
        return GmailAuthUrlResponse(
            configured=False,
            auth_url=None,
            scopes=requested_scopes,
            redirect_uri=settings.google_redirect_uri,
            message=(
                "Google OAuth 2.0 credentials (GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET) are not configured in backend/.env. "
                "Follow the Google Cloud OAuth setup guide in README.md and restart the backend."
            ),
        )

    state_token = jwt.encode(
        {
            "sub": str(user.id),
            "purpose": "gmail_oauth",
            "nonce": secrets.token_urlsafe(12),
            "include_send_scope": include_send_scope,
            "exp": int((datetime.now(timezone.utc) + timedelta(minutes=15)).timestamp()),
        },
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )
    auth_url, scopes = GmailEmailProvider.build_auth_url(
        state=state_token,
        include_send_scope=include_send_scope,
        login_hint=login_hint,
    )
    return GmailAuthUrlResponse(
        configured=True,
        auth_url=auth_url,
        scopes=scopes,
        redirect_uri=settings.google_redirect_uri,
        message=(
            "Authorize Google OAuth 2.0 with read + send permissions."
            if include_send_scope
            else "Authorize Google OAuth 2.0 with minimum read-only Gmail permissions."
        ),
    )


def handle_gmail_oauth_callback(db: Session, *, code: str, state: str) -> EmailAccountResponse:
    settings = get_settings()
    if not settings.has_gmail_oauth:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Gmail OAuth credentials are not configured on the backend.",
        )

    # 1. Validate signed CSRF state JWT
    try:
        state_data = jwt.decode(state, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        if state_data.get("purpose") != "gmail_oauth":
            raise ValueError("Invalid OAuth state purpose")
        user_id = int(state_data["sub"])
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OAuth state parameter. Please initiate Gmail connection again.",
        )

    # 2. Verify user exists, then IMMEDIATELY end read transaction before external Google HTTP calls
    user_exists = (
        db.query(User.id)
        .filter(User.id == user_id, User.is_active.is_(True))
        .first()
    )
    _release_read_tx(db)
    if not user_exists:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User account for OAuth state not found.")

    # 3. Single-use OAuth authorization code exchange (NEVER retried, ZERO open DB transactions)
    try:
        token_data = GmailEmailProvider.exchange_code_for_tokens(code)
        access_token = token_data["access_token"]
        refresh_token = token_data.get("refresh_token")
        expires_in = int(token_data.get("expires_in", 3600))
        granted_scopes = token_data.get("scope", GMAIL_READONLY_SCOPE)
        gmail_address = GmailEmailProvider.fetch_profile_email(access_token).lower()
        if not gmail_address:
            raise ValueError("Unable to retrieve Gmail address from Google profile.")
    except Exception as exc:
        logger.warning("Gmail OAuth exchange failed for user_id=%s (%s)", user_id, type(exc).__name__)
        log_audit_event(
            db,
            user_id=user_id,
            action="email_account.gmail_connect_failed",
            resource_type="email_account",
            status="failed",
            details={"error_type": type(exc).__name__},
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to complete Gmail OAuth token exchange ({type(exc).__name__}). Verify redirect URI and client credentials.",
        )

    # 4. Encrypt tokens in memory, then persist in a short, retried local SQLite transaction
    encrypted_access = encrypt_secret(access_token)
    encrypted_refresh = encrypt_secret(refresh_token)
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)

    def _upsert_gmail_account() -> EmailAccountResponse:
        existing = (
            db.query(EmailAccount)
            .filter(
                EmailAccount.user_id == user_id,
                EmailAccount.provider == "gmail",
                EmailAccount.email_address == gmail_address,
            )
            .first()
        )
        if existing:
            existing.encrypted_access_token = encrypted_access
            if encrypted_refresh:
                existing.encrypted_refresh_token = encrypted_refresh
            existing.token_expires_at = expires_at
            merged_scopes = " ".join(sorted(set((existing.scopes or "").split() + granted_scopes.split())))
            existing.scopes = merged_scopes
            existing.is_active = True
            account = existing
        else:
            account = EmailAccount(
                user_id=user_id,
                provider="gmail",
                email_address=gmail_address,
                display_name=gmail_address,
                is_mock=False,
                is_active=True,
                scopes=granted_scopes,
                encrypted_access_token=encrypted_access,
                encrypted_refresh_token=encrypted_refresh,
                token_expires_at=expires_at,
            )
            db.add(account)

        db.commit()
        db.refresh(account)
        return serialize_account(account)

    account_response = run_with_sqlite_retry(
        _upsert_gmail_account,
        db=db,
        operation_name="gmail_oauth_token_store",
    )

    log_audit_event(
        db,
        user_id=user_id,
        action="email_account.gmail_connected",
        resource_type="email_account",
        resource_id=str(account_response.id),
        details={"email_address": account_response.email_address, "scopes": account_response.scopes},
    )
    return account_response


def disconnect_account(db: Session, user: User, account_id: int) -> dict:
    account = (
        db.query(EmailAccount)
        .filter(EmailAccount.id == account_id, EmailAccount.user_id == user.id)
        .first()
    )
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connected email account not found.")

    provider_name = account.provider
    email_address = account.email_address
    token_to_revoke = None
    if account.provider == "gmail" and not account.is_mock:
        token_to_revoke = decrypt_secret(account.encrypted_refresh_token) or decrypt_secret(
            account.encrypted_access_token
        )

    # Release DB snapshot before external revocation call
    _release_read_tx(db)

    if token_to_revoke:
        GmailEmailProvider.revoke_token(token_to_revoke)

    def _deactivate() -> None:
        acct = (
            db.query(EmailAccount)
            .filter(EmailAccount.id == account_id, EmailAccount.user_id == user.id)
            .first()
        )
        if not acct:
            _release_read_tx(db)
            return
        acct.is_active = False
        acct.encrypted_access_token = None
        acct.encrypted_refresh_token = None
        acct.token_expires_at = None
        db.commit()

    run_with_sqlite_retry(_deactivate, db=db, operation_name="email_account_disconnect")

    log_audit_event(
        db,
        user_id=user.id,
        action="email_account.disconnected",
        resource_type="email_account",
        resource_id=str(account_id),
        details={"provider": provider_name, "email_address": email_address},
    )
    return {"message": f"Disconnected {email_address} and revoked stored OAuth tokens."}


def get_active_account(
    db: Session,
    user: User,
    account_id: Optional[int] = None,
) -> Optional[EmailAccount]:
    settings = get_settings()
    query = db.query(EmailAccount).filter(
        EmailAccount.user_id == user.id,
        EmailAccount.is_active.is_(True),
    )
    if not settings.effective_allow_mock_mode:
        query = query.filter(EmailAccount.is_mock.is_(False))
    if account_id is not None:
        return query.filter(EmailAccount.id == account_id).first()
    accounts = query.order_by(EmailAccount.is_mock.asc(), EmailAccount.created_at.desc()).all()
    return accounts[0] if accounts else None


def ensure_send_permission(account: EmailAccount) -> None:
    """Verify the connected account explicitly holds sending permission before dispatching."""
    if account.is_mock:
        settings = get_settings()
        if not settings.effective_allow_mock_mode:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Mock email delivery is disabled in production mode. Connect a real Gmail account.",
            )
        return

    if account.provider == "gmail":
        scopes = set((account.scopes or "").split())
        if GMAIL_SEND_SCOPE not in scopes and "https://mail.google.com/" not in scopes and "https://mail.google.com" not in scopes:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Gmail account {account.email_address} is connected with read-only permissions. "
                    "Click 'Enable Gmail Sending' in Settings to authorize the gmail.send permission before sending."
                ),
            )


def get_valid_access_token(db: Session, account: EmailAccount) -> Optional[str]:
    """Decrypts and refreshes OAuth tokens server-side with per-account lock and decoupled DB write."""
    if account.is_mock:
        return None

    account_id = account.id
    access_token = decrypt_secret(account.encrypted_access_token)
    now = datetime.now(timezone.utc)
    expires_at = account.token_expires_at
    if expires_at and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    # Fast path: valid non-expired token (zero DB writes)
    if access_token and (not expires_at or expires_at > now + timedelta(minutes=2)):
        return access_token

    # Serialize concurrent refreshes for the same account so two threads don't race on Google + SQLite
    with account_token_refresh_lock(account_id):
        _release_read_tx(db)
        fresh = db.query(EmailAccount).filter(EmailAccount.id == account_id).first()
        if not fresh:
            _release_read_tx(db)
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connected Gmail account not found.")

        fresh_access = decrypt_secret(fresh.encrypted_access_token)
        fresh_exp = fresh.token_expires_at
        if fresh_exp and fresh_exp.tzinfo is None:
            fresh_exp = fresh_exp.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        if fresh_access and (not fresh_exp or fresh_exp > now + timedelta(minutes=2)):
            _release_read_tx(db)
            return fresh_access

        refresh_token = decrypt_secret(fresh.encrypted_refresh_token)
        _release_read_tx(db)

        if not refresh_token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Gmail OAuth access token expired and no refresh token is stored. Please reconnect Gmail in Settings.",
            )

        # Call Google token refresh OUTSIDE any DB transaction
        try:
            refreshed = GmailEmailProvider.refresh_access_token(refresh_token)
        except Exception as exc:
            logger.warning("Gmail token refresh failed for account_id=%s (%s)", account_id, type(exc).__name__)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Failed to refresh Gmail OAuth token ({type(exc).__name__}). Please reconnect Gmail in Settings.",
            )

        new_access = refreshed["access_token"]
        expires_in = int(refreshed.get("expires_in", 3600))
        encrypted_new = encrypt_secret(new_access)
        new_expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)

        def _persist_refreshed() -> None:
            target = db.query(EmailAccount).filter(EmailAccount.id == account_id).first()
            if target:
                target.encrypted_access_token = encrypted_new
                target.token_expires_at = new_expires_at
                db.commit()
            else:
                _release_read_tx(db)

        run_with_sqlite_retry(_persist_refreshed, db=db, operation_name="gmail_token_refresh_store")
        return new_access
