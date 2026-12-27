"""Tests for real-integration production defaults, Gmail OAuth callback/scopes/threading, Gemini error propagation, bounce/opt-out follow-ups, and SSRF protection."""

import os
from datetime import datetime, timezone
from unittest.mock import patch

from app.core.config import get_settings
from app.core.security import decrypt_secret
from app.integrations.ai_provider import AIProviderError, GeminiAIProvider
from app.integrations.email_provider import GmailEmailProvider, SendEmailResult
from app.models.email_account import EmailAccount
from app.models.inbox import EmailThread, InboxMessage
from tests.conftest import register_and_login


def _set_prod_env(monkeypatch, **extra):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("ALLOW_MOCK_MODE", "false")
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    for k, v in extra.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()


def test_production_mode_blocks_mock_and_excludes_demo_records(client, db_session, monkeypatch):
    headers = register_and_login(client, "realuser@gmail.com", "Real User")

    # Seed one demo record and one real record directly to verify non-destructive exclusion
    real_acct = EmailAccount(
        user_id=1,
        provider="gmail",
        email_address="realuser@gmail.com",
        display_name="Real Gmail",
        is_mock=False,
        is_active=True,
        scopes="https://www.googleapis.com/auth/gmail.readonly",
    )
    db_session.add(real_acct)
    db_session.flush()

    db_session.add_all(
        [
            InboxMessage(
                user_id=1,
                email_account_id=real_acct.id,
                provider_message_id="real-msg-1",
                provider_thread_id="real-th-1",
                sender_name="Hiring Team",
                sender_email="hiring@company.org",
                recipient_email="realuser@gmail.com",
                subject="Real Interview Invite",
                body_text="Real body",
                received_at=datetime.now(timezone.utc),
                direction="inbound",
                category="IMPORTANT",
                is_important=True,
                is_demo=False,
            ),
            InboxMessage(
                user_id=1,
                email_account_id=real_acct.id,
                provider_message_id="demo-msg-1",
                provider_thread_id="demo-th-1",
                sender_name="Demo Sender",
                sender_email="demo@example.com",
                recipient_email="realuser@gmail.com",
                subject="Old Demo Email",
                body_text="Demo body",
                received_at=datetime.now(timezone.utc),
                direction="inbound",
                category="IMPORTANT",
                is_important=True,
                is_demo=True,
            ),
        ]
    )
    db_session.commit()

    _set_prod_env(monkeypatch)
    try:
        # 1. Health reports unconfigured Gemini & mock disabled
        h = client.get("/api/health").json()
        assert h["ai_mode"] == "unconfigured"
        assert h["allow_mock_mode"] is False

        # 2. Mock mailbox endpoint is blocked in production mode
        mock_block = client.post(
            "/api/accounts/mock/connect",
            headers=headers,
            json={"email_address": "fake@demo.example.com", "seed_sample_emails": True},
        )
        assert mock_block.status_code == 403

        # 3. Sample company directory is blocked in production mode
        sample_block = client.post(
            "/api/outreach/discover",
            headers=headers,
            json={"objective": "job_opportunity", "include_sample_directory": True},
        )
        assert sample_block.status_code == 403

        # 4. Calling AI without GEMINI_API_KEY returns 503 instead of faking a mock reply
        ai_block = client.post(
            "/api/replies/generate",
            headers=headers,
            json={
                "recipient_email": "hiring@company.org",
                "original_subject": "Interview",
                "original_body": "When are you available?",
                "user_hint": "Tuesday afternoon works",
                "tone": "professional",
            },
        )
        assert ai_block.status_code == 503
        assert "GEMINI_API_KEY" in ai_block.json()["detail"]

        # 5. Dashboard & inbox strictly exclude demo records without deleting them
        stats = client.get("/api/dashboard/stats", headers=headers).json()
        assert stats["total_replies_received"] == 1
        assert stats["important_inbox_emails"] == 1
        assert stats["excluded_demo_records"] == 1
        assert stats["contains_demo_data"] is False

        inbox = client.get("/api/inbox", headers=headers).json()
        assert inbox["total"] == 1
        assert inbox["items"][0]["subject"] == "Real Interview Invite"
    finally:
        monkeypatch.setenv("APP_ENV", "test")
        monkeypatch.setenv("AI_PROVIDER", "mock")
        get_settings.cache_clear()


def test_gemini_error_never_silently_falls_back_to_mock(client, monkeypatch):
    headers = register_and_login(client, "geminitest@gmail.com", "Gemini Tester")
    _set_prod_env(monkeypatch, GEMINI_API_KEY="test-fake-gemini-api-key-for-error-propagation")
    try:
        with patch.object(
            GeminiAIProvider,
            "generate_reply",
            side_effect=AIProviderError(
                "Gemini API rate limit or free-tier quota exceeded.",
                status_code=429,
                code="quota_exceeded",
            ),
        ):
            resp = client.post(
                "/api/replies/generate",
                headers=headers,
                json={
                    "recipient_email": "person@company.org",
                    "original_subject": "Hello",
                    "original_body": "Checking in",
                    "user_hint": "Sounds great",
                    "tone": "professional",
                },
            )
            assert resp.status_code == 429
            assert resp.json()["error_code"] == "quota_exceeded"
    finally:
        monkeypatch.setenv("APP_ENV", "test")
        monkeypatch.setenv("AI_PROVIDER", "mock")
        monkeypatch.setenv("GEMINI_API_KEY", "")
        get_settings.cache_clear()


def test_gmail_oauth_flow_scopes_encryption_and_threaded_reply(client, db_session, monkeypatch):
    headers = register_and_login(client, "oauthuser@gmail.com", "OAuth User")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-client-id.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-client-secret-value")
    monkeypatch.setenv("FRONTEND_URL", "http://localhost:5173")
    get_settings.cache_clear()

    try:
        # 1. Auth URL defaults to minimum read-only scopes + select_account consent
        auth_ro = client.get("/api/accounts/gmail/auth-url?include_send_scope=false", headers=headers)
        assert auth_ro.status_code == 200
        url_ro = auth_ro.json()["auth_url"]
        assert "gmail.readonly" in url_ro
        assert "gmail.send" not in url_ro
        assert "select_account" in url_ro

        # Extract signed CSRF state from auth_url
        from urllib.parse import parse_qs, urlparse

        state = parse_qs(urlparse(url_ro).query)["state"][0]

        # 2. Tampered state must fail CSRF check
        bad_cb = client.get("/api/accounts/gmail/callback?code=abc&state=tampered&format=json")
        assert bad_cb.status_code == 400

        # 3. Cancelled OAuth redirects cleanly back to frontend
        cancel_cb = client.get("/api/accounts/gmail/callback?error=access_denied", follow_redirects=False)
        assert cancel_cb.status_code == 307
        assert "gmail_oauth=error" in cancel_cb.headers["location"]

        # 4. Valid OAuth callback exchanges tokens, encrypts at rest, and redirects cleanly
        with (
            patch.object(
                GmailEmailProvider,
                "exchange_code_for_tokens",
                return_value={
                    "access_token": "test-access-token-secret-value",
                    "refresh_token": "test-refresh-token-secret-value",
                    "expires_in": 3600,
                    "scope": "https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/userinfo.email",
                },
            ),
            patch.object(GmailEmailProvider, "fetch_profile_email", return_value="oauthuser@gmail.com"),
        ):
            ok_cb = client.get(
                f"/api/accounts/gmail/callback?code=valid-auth-code&state={state}",
                follow_redirects=False,
            )
            assert ok_cb.status_code == 307
            assert "gmail_oauth=success" in ok_cb.headers["location"]
            assert "oauthuser%40gmail.com" in ok_cb.headers["location"]

        # Verify encrypted tokens in DB (never plaintext) & never exposed via API
        acct = db_session.query(EmailAccount).filter(EmailAccount.email_address == "oauthuser@gmail.com").first()
        assert acct is not None
        assert "test-access-token-secret-value" not in (acct.encrypted_access_token or "")
        assert decrypt_secret(acct.encrypted_access_token) == "test-access-token-secret-value"

        api_accts = client.get("/api/accounts", headers=headers).json()
        assert len(api_accts) == 1
        assert api_accts[0]["has_send_scope"] is False
        assert "encrypted_access_token" not in api_accts[0]

        # 5. Seed a real Gmail inbox thread + message and test read-only send block -> upgrade -> threaded reply
        thread = EmailThread(
            user_id=acct.user_id,
            email_account_id=acct.id,
            provider_thread_id="gmail-thread-999",
            subject="Project Kickoff",
            last_message_at=datetime.now(timezone.utc),
        )
        db_session.add(thread)
        db_session.flush()
        msg = InboxMessage(
            user_id=acct.user_id,
            email_account_id=acct.id,
            thread_id=thread.id,
            provider_message_id="gmail-msg-999",
            provider_thread_id="gmail-thread-999",
            rfc_message_id="<orig-999@partner.org>",
            sender_name="Partner Lead",
            sender_email="lead@partner.org",
            recipient_email="oauthuser@gmail.com",
            subject="Project Kickoff",
            body_text="Can we meet Thursday?",
            received_at=datetime.now(timezone.utc),
            direction="inbound",
            category="IMPORTANT",
            is_demo=False,
        )
        db_session.add(msg)
        db_session.commit()

        draft = client.post(
            "/api/replies/generate",
            headers=headers,
            json={"inbox_message_id": msg.id, "user_hint": "Thursday at 2pm works.", "tone": "professional"},
        ).json()
        client.post("/api/replies/approve", headers=headers, json={"draft_id": draft["id"]})

        # Blocked with 403 because account only has gmail.readonly so far!
        ro_send = client.post("/api/replies/send", headers=headers, json={"draft_id": draft["id"]})
        assert ro_send.status_code == 403
        assert "gmail.send" in ro_send.json()["detail"]

        # Upgrade account scopes to include gmail.send and send reply within Gmail thread
        acct.scopes = acct.scopes + " https://www.googleapis.com/auth/gmail.send"
        db_session.commit()

        with patch.object(
            GmailEmailProvider,
            "send_message",
            return_value=SendEmailResult(
                provider_message_id="gmail-sent-1000",
                provider_thread_id="gmail-thread-999",
                delivery_mode="gmail_live",
                is_demo=False,
            ),
        ) as mock_send:
            sent = client.post("/api/replies/send", headers=headers, json={"draft_id": draft["id"]})
            assert sent.status_code == 200
            assert sent.json()["status"] == "sent"
            assert sent.json()["delivery_mode"] == "gmail_live"
            # Verify RFC threading headers and Gmail threadId were passed!
            call_kwargs = mock_send.call_args.kwargs
            assert call_kwargs["thread_id"] == "gmail-thread-999"
            assert call_kwargs["in_reply_to"] == "<orig-999@partner.org>"

        # Full conversation thread view now includes both inbound + outbound messages
        conv = client.get(f"/api/inbox/threads/{thread.id}", headers=headers).json()
        assert len(conv["messages"]) == 2
        assert conv["messages"][1]["direction"] == "outbound"
    finally:
        monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
        monkeypatch.delenv("GOOGLE_CLIENT_SECRET", raising=False)
        get_settings.cache_clear()


def test_followup_auto_suppresses_on_bounce_and_optout_reply(client, db_session):
    headers = register_and_login(client, "bounce@example.com", "Bounce Tester")
    conn = client.post(
        "/api/accounts/mock/connect",
        headers=headers,
        json={"email_address": "bounce@demo.example.com", "seed_sample_emails": False},
    ).json()

    fu_bounce = client.post(
        "/api/followups",
        headers=headers,
        json={
            "recipient_name": "Invalid Contact",
            "recipient_email": "nonexistent@company.org",
            "company_name": "Company Org",
            "original_subject": "Intro",
            "interval_days": 3,
            "auto_send_permitted": False,
        },
    ).json()
    fu_optout = client.post(
        "/api/followups",
        headers=headers,
        json={
            "recipient_name": "Busy Exec",
            "recipient_email": "exec@company.org",
            "company_name": "Company Org",
            "original_subject": "Partnership",
            "interval_days": 3,
            "auto_send_permitted": False,
        },
    ).json()

    acct = db_session.query(EmailAccount).filter(EmailAccount.id == conn["id"]).first()
    db_session.add_all(
        [
            InboxMessage(
                user_id=acct.user_id,
                email_account_id=acct.id,
                provider_message_id="bounce-dsn-1",
                provider_thread_id="th-dsn-1",
                sender_name="Mail Delivery Subsystem",
                sender_email="mailer-daemon@googlemail.com",
                recipient_email=acct.email_address,
                subject="Delivery Status Notification (Failure)",
                body_text="Address not found: Your message wasn't delivered to nonexistent@company.org because the address couldn't be found.",
                received_at=datetime.now(timezone.utc),
                direction="inbound",
                category="NORMAL",
            ),
            InboxMessage(
                user_id=acct.user_id,
                email_account_id=acct.id,
                provider_message_id="optout-reply-1",
                provider_thread_id="th-opt-1",
                sender_name="Busy Exec",
                sender_email="exec@company.org",
                recipient_email=acct.email_address,
                subject="Re: Partnership",
                body_text="No thanks, please unsubscribe and remove me from your list.",
                received_at=datetime.now(timezone.utc),
                direction="inbound",
                category="NORMAL",
            ),
        ]
    )
    db_session.commit()

    check = client.post("/api/followups/check-replies", headers=headers).json()
    assert check["suppressed"] == 2

    items = {f["id"]: f for f in client.get("/api/followups", headers=headers).json()}
    assert items[fu_bounce["id"]]["status"] == "suppressed"
    assert items[fu_optout["id"]]["status"] == "suppressed"


def test_website_inspector_blocks_ssrf_private_urls(client):
    headers = register_and_login(client, "ssrf@example.com", "SSRF Tester")
    for bad_url in ("http://127.0.0.1:8000", "http://localhost/secret", "file:///etc/passwd"):
        resp = client.post(
            "/api/outreach/companies/inspect-website",
            headers=headers,
            json={"website_url": bad_url},
        )
        assert resp.status_code == 400
