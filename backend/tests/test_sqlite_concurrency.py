"""Regression tests for SQLite WAL mode, busy timeout, concurrent inbox sync, OAuth token storage, retries, and rollback."""

import sqlite3
import threading
import time
from datetime import datetime, timezone
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.core.security import decrypt_secret, encrypt_secret
from app.database.init_db import init_db
from app.database.session import _build_engine, get_db, run_with_sqlite_retry
from app.integrations.ai_provider import EmailClassificationOutput, MockAIProvider
from app.integrations.email_provider import FetchedEmail, FetchMessagesResult, GmailEmailProvider
from app.main import create_app
from app.models.email_account import EmailAccount
from app.models.inbox import InboxMessage
from app.models.user import User


def _make_file_sqlite_client(tmp_path):
    db_file = tmp_path / "concurrency_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    eng = _build_engine(db_url)
    init_db(bind_engine=eng)
    LocalSession = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    app = create_app(db_engine=eng)

    def _override_get_db():
        db = LocalSession()
        try:
            yield db
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    return eng, LocalSession, TestClient(app)


def test_file_backed_sqlite_enables_wal_and_busy_timeout(tmp_path):
    eng, _LocalSession, _client = _make_file_sqlite_client(tmp_path)
    try:
        with eng.connect() as conn:
            journal = conn.execute(text("PRAGMA journal_mode")).scalar()
            busy_ms = conn.execute(text("PRAGMA busy_timeout")).scalar()
            fk = conn.execute(text("PRAGMA foreign_keys")).scalar()
            assert str(journal).lower() == "wal"
            assert int(busy_ms) == 30000
            assert int(fk) == 1
    finally:
        eng.dispose()


def test_concurrent_inbox_sync_returns_409_and_allows_concurrent_oauth_callback(tmp_path, monkeypatch):
    """Reproduces the exact production crash: slow Gmail sync + AI classification running while
    a second sync click AND a Gmail OAuth callback arrive concurrently on file-backed SQLite WAL."""
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("AI_PROVIDER", "mock")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-cid.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-csec-secret")
    monkeypatch.setenv("FRONTEND_URL", "http://localhost:5173")
    get_settings.cache_clear()

    eng, LocalSession, client = _make_file_sqlite_client(tmp_path)
    try:
        # Register user
        reg = client.post(
            "/api/auth/register",
            json={"full_name": "Concurrency User", "email": "conc@gmail.com", "password": "StrongPassword123!"},
        )
        assert reg.status_code == 201
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
        user_id = reg.json()["user"]["id"]

        # Seed a real Gmail account row (no live Google network call)
        with LocalSession() as s:
            acct = EmailAccount(
                user_id=user_id,
                provider="gmail",
                email_address="conc@gmail.com",
                display_name="conc@gmail.com",
                is_mock=False,
                is_active=True,
                scopes="https://www.googleapis.com/auth/gmail.readonly",
                encrypted_access_token=encrypt_secret("test-initial-access-token"),
                encrypted_refresh_token=encrypt_secret("test-initial-refresh-token"),
            )
            s.add(acct)
            s.commit()

        # Prepare a valid signed OAuth state for concurrent callback
        auth_url = client.get("/api/accounts/gmail/auth-url?include_send_scope=true", headers=headers).json()["auth_url"]
        oauth_state = parse_qs(urlparse(auth_url).query)["state"][0]

        sync_in_progress = threading.Event()
        release_sync = threading.Event()

        sample_batch = [
            FetchedEmail(
                provider_message_id=f"gmail-concurrent-{i}",
                provider_thread_id=f"gmail-thread-{i % 4}",
                rfc_message_id=f"<msg-{i}@sender.org>",
                sender_name=f"Sender {i}",
                sender_email=f"sender{i}@company.org",
                recipient_email="conc@gmail.com",
                subject=f"Important Interview Update #{i}",
                snippet=f"Snippet {i}",
                body_text=f"Hello, let us schedule interview #{i}.",
                body_html=f"<p>Hello #{i}</p>",
                received_at=datetime.now(timezone.utc),
                direction="inbound",
                is_demo=False,
            )
            for i in range(15)
        ]

        def slow_fetch(*args, **kwargs):
            sync_in_progress.set()
            release_sync.wait(timeout=5.0)
            return FetchMessagesResult(messages=sample_batch, next_page_token="next-page-2")

        def slow_classify(self, **kwargs):
            time.sleep(0.02)
            return EmailClassificationOutput(
                category="IMPORTANT",
                priority_score=85,
                summary="Interview scheduling message.",
                reason="Matched interview context.",
                security_flags=[],
            )

        results = {}

        def run_sync_1():
            results["sync1"] = client.post("/api/inbox/sync", headers=headers, json={"max_results": 15})

        with (
            patch.object(GmailEmailProvider, "fetch_messages", side_effect=slow_fetch),
            patch.object(MockAIProvider, "classify_email", slow_classify),
            patch.object(
                GmailEmailProvider,
                "exchange_code_for_tokens",
                return_value={
                    "access_token": "test-refreshed-oauth-access-token",
                    "refresh_token": "test-refreshed-oauth-refresh-token",
                    "expires_in": 3600,
                    "scope": "https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/gmail.send",
                },
            ),
            patch.object(GmailEmailProvider, "fetch_profile_email", return_value="conc@gmail.com"),
        ):
            t1 = threading.Thread(target=run_sync_1)
            t1.start()
            assert sync_in_progress.wait(timeout=3.0)

            # 1. Second overlapping sync for the SAME account must return 409 Conflict immediately (no DB lock!)
            sync2 = client.post("/api/inbox/sync", headers=headers, json={"max_results": 15})
            assert sync2.status_code == 409
            assert "already in progress" in sync2.json()["detail"].lower()

            # 2. Concurrent OAuth callback saving tokens while sync #1 is active must SUCCEED cleanly!
            cb = client.get(
                f"/api/accounts/gmail/callback?code=single-use-code-123&state={oauth_state}",
                follow_redirects=False,
            )
            assert cb.status_code == 307
            assert "gmail_oauth=success" in cb.headers["location"]

            # 3. Concurrent dashboard read while sync #1 is active must also SUCCEED cleanly!
            dash = client.get("/api/dashboard/stats", headers=headers)
            assert dash.status_code == 200

            release_sync.set()
            t1.join(timeout=10.0)

            assert results["sync1"].status_code == 200, results["sync1"].text
            body1 = results["sync1"].json()
            assert body1["synced_count"] == 15
            assert body1["classified_count"] == 15
            assert body1["next_page_token"] == "next-page-2"

            # 4. Repeating sync after completion must succeed and skip all 15 duplicates
            sync3 = client.post("/api/inbox/sync", headers=headers, json={"max_results": 15})
            assert sync3.status_code == 200
            assert sync3.json()["synced_count"] == 0
            assert sync3.json()["duplicates_skipped"] == 15

        # Verify encrypted OAuth tokens were preserved cleanly
        with LocalSession() as s:
            updated_acct = s.query(EmailAccount).filter(EmailAccount.email_address == "conc@gmail.com").first()
            assert decrypt_secret(updated_acct.encrypted_access_token) == "test-refreshed-oauth-access-token"
            assert "gmail.send" in updated_acct.scopes
            assert s.query(InboxMessage).filter(InboxMessage.email_account_id == updated_acct.id).count() == 15
    finally:
        eng.dispose()
        monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
        monkeypatch.delenv("GOOGLE_CLIENT_SECRET", raising=False)
        get_settings.cache_clear()


def test_oauth_retry_retries_sqlite_write_only_never_code_exchange(client, db_session, monkeypatch):
    headers = {
        "Authorization": "Bearer "
        + client.post(
            "/api/auth/register",
            json={"full_name": "Retry User", "email": "retry@gmail.com", "password": "StrongPassword123!"},
        ).json()["access_token"]
    }
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-cid.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-csec-secret")
    get_settings.cache_clear()

    try:
        auth_url = client.get("/api/accounts/gmail/auth-url", headers=headers).json()["auth_url"]
        state = parse_qs(urlparse(auth_url).query)["state"][0]

        original_commit = db_session.commit
        commit_calls = {"n": 0}

        def flaky_commit():
            commit_calls["n"] += 1
            if commit_calls["n"] <= 2:
                raise OperationalError(
                    "UPDATE email_accounts SET encrypted_access_token=?",
                    {"encrypted_access_token": "SECRET_CIPHERTEXT_MUST_NOT_LEAK"},
                    sqlite3.OperationalError("database is locked"),
                )
            return original_commit()

        with (
            patch.object(
                GmailEmailProvider,
                "exchange_code_for_tokens",
                return_value={
                    "access_token": "test-once-only-access-token",
                    "refresh_token": "test-once-only-refresh-token",
                    "expires_in": 3600,
                    "scope": "https://www.googleapis.com/auth/gmail.readonly",
                },
            ) as mock_exchange,
            patch.object(GmailEmailProvider, "fetch_profile_email", return_value="retry@gmail.com"),
            patch.object(db_session, "commit", side_effect=flaky_commit),
        ):
            resp = client.get(
                f"/api/accounts/gmail/callback?code=one-time-auth-code&state={state}",
                follow_redirects=False,
            )
            assert resp.status_code == 307
            assert "gmail_oauth=success" in resp.headers["location"]
            # CRITICAL: Google OAuth code exchange MUST have been called exactly once!
            assert mock_exchange.call_count == 1
            assert commit_calls["n"] >= 3
    finally:
        monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
        monkeypatch.delenv("GOOGLE_CLIENT_SECRET", raising=False)
        get_settings.cache_clear()


def test_oauth_callback_persistent_db_lock_redirects_safely_without_leaking_secrets(client, monkeypatch):
    headers = {
        "Authorization": "Bearer "
        + client.post(
            "/api/auth/register",
            json={"full_name": "Safe Redirect", "email": "safe@gmail.com", "password": "StrongPassword123!"},
        ).json()["access_token"]
    }
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-cid.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-csec-secret")
    monkeypatch.setenv("FRONTEND_URL", "http://localhost:5173")
    get_settings.cache_clear()

    try:
        auth_url = client.get("/api/accounts/gmail/auth-url", headers=headers).json()["auth_url"]
        state = parse_qs(urlparse(auth_url).query)["state"][0]

        lock_err = OperationalError(
            "INSERT INTO email_accounts VALUES (?)",
            {"encrypted_access_token": "SENSITIVE_TOKEN_VALUE_XYZ"},
            sqlite3.OperationalError("database is locked"),
        )
        with patch("app.api.routes.accounts.handle_gmail_oauth_callback", side_effect=lock_err):
            resp = client.get(
                f"/api/accounts/gmail/callback?code=SUPER_SECRET_OAUTH_CODE&state={state}",
                follow_redirects=False,
            )
            assert resp.status_code == 307
            loc = resp.headers["location"]
            assert "gmail_oauth=error" in loc
            assert "temporarily+busy" in loc or "temporarily%20busy" in loc
            assert "SENSITIVE_TOKEN_VALUE_XYZ" not in loc
            assert "SUPER_SECRET_OAUTH_CODE" not in loc
    finally:
        monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
        monkeypatch.delenv("GOOGLE_CLIENT_SECRET", raising=False)
        get_settings.cache_clear()


def test_sqlite_retry_rolls_back_and_recovers_session(tmp_path):
    eng, LocalSession, _client = _make_file_sqlite_client(tmp_path)
    try:
        with LocalSession() as db:
            attempts = {"n": 0}

            def op():
                attempts["n"] += 1
                db.add(User(email=f"rollback{attempts['n']}@example.com", full_name="Rollback", password_hash="x"))
                if attempts["n"] == 1:
                    raise OperationalError("INSERT", {}, sqlite3.OperationalError("database is locked"))
                db.commit()
                return "ok"

            assert run_with_sqlite_retry(op, db=db, base_delay=0.01, max_attempts=3) == "ok"
            assert attempts["n"] == 2
            # Attempt 1 was rolled back cleanly so only attempt 2 persisted
            users = db.query(User).all()
            assert len(users) == 1
            assert users[0].email == "rollback2@example.com"
    finally:
        eng.dispose()


def test_sensitive_log_filter_redacts_oauth_codes_states_and_tokens():
    import logging
    from app.core.audit import SensitiveDataLogFilter

    flt = SensitiveDataLogFilter()
    rec = logging.LogRecord(
        name="uvicorn.access",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg='%s - "%s %s HTTP/%s" %d',
        args=(
            "127.0.0.1:50000",
            "GET",
            "/api/accounts/gmail/callback?code=4/0AbSecretAuthCode123&state=eyJhbGciOiJIUzI1NiJ9.secret&scope=gmail.readonly",
            "1.1",
            307,
        ),
        exc_info=None,
    )
    assert flt.filter(rec) is True
    formatted = rec.getMessage()
    assert "4/0AbSecretAuthCode123" not in formatted
    assert "eyJhbGciOiJIUzI1NiJ9.secret" not in formatted
    assert "code=[REDACTED]" in formatted
    assert "state=[REDACTED]" in formatted

    dummy_access = "ya29" + ".dummy_unit_test_access_token_value"
    dummy_refresh = "1/" + "/dummy_unit_test_refresh_token_value"
    tok_rec = logging.LogRecord(
        name="httpx",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=f"Authorization: Bearer {dummy_access} refresh={dummy_refresh}",
        args=(),
        exc_info=None,
    )
    assert flt.filter(tok_rec) is True
    tok_msg = tok_rec.getMessage()
    assert dummy_access not in tok_msg
    assert dummy_refresh not in tok_msg
