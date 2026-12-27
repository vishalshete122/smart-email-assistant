"""Tests for Follow-up tracking, approval enforcement, automatic cancellation on reply, and opt-out suppression."""

from datetime import datetime, timezone

from app.models.email_account import EmailAccount
from app.models.inbox import InboxMessage
from tests.conftest import register_and_login


def test_followup_permission_and_auto_cancellation_on_reply(client, db_session):
    headers = register_and_login(client)
    conn = client.post(
        "/api/accounts/mock/connect",
        headers=headers,
        json={"email_address": "alex@demo.example.com", "seed_sample_emails": False},
    )
    account_id = conn.json()["id"]

    # Create a follow-up manually
    fu_resp = client.post(
        "/api/followups",
        headers=headers,
        json={
            "recipient_name": "Elena Rostova",
            "recipient_email": "elena.rostova@northstarlabs.example.com",
            "company_name": "Northstar Labs",
            "original_subject": "Full-Stack Role Inquiry",
            "interval_days": 3,
            "auto_send_permitted": False,
        },
    )
    assert fu_resp.status_code == 201
    fu_id = fu_resp.json()["id"]

    # Sending follow-up without approval or auto-send permission must return 403
    blocked = client.post(f"/api/followups/{fu_id}/send", headers=headers)
    assert blocked.status_code == 403

    # Simulate an incoming reply from Elena in the inbox
    acct = db_session.query(EmailAccount).filter(EmailAccount.id == account_id).first()
    incoming = InboxMessage(
        user_id=acct.user_id,
        email_account_id=acct.id,
        provider_message_id="reply-from-elena-1",
        provider_thread_id="thread-elena-1",
        sender_name="Elena Rostova",
        sender_email="elena.rostova@northstarlabs.example.com",
        recipient_email=acct.email_address,
        subject="Re: Full-Stack Role Inquiry",
        body_text="Thanks for reaching out! Let's schedule a call.",
        received_at=datetime.now(timezone.utc),
        direction="inbound",
        category="IMPORTANT",
        is_demo=True,
    )
    db_session.add(incoming)
    db_session.commit()

    # Check replies -> follow-up must automatically cancel!
    check = client.post("/api/followups/check-replies", headers=headers)
    assert check.status_code == 200
    assert check.json()["cancelled_by_reply"] == 1

    followups = client.get("/api/followups", headers=headers).json()
    target = next(f for f in followups if f["id"] == fu_id)
    assert target["status"] == "cancelled_reply_received"

    # Even trying to send a cancelled follow-up must fail (409)
    after_cancel = client.post(f"/api/followups/{fu_id}/send", headers=headers)
    assert after_cancel.status_code == 409


def test_followup_suppressed_on_opt_out_and_api_errors(client):
    headers = register_and_login(client, "fu2@example.com", "FU Tester")
    fu_resp = client.post(
        "/api/followups",
        headers=headers,
        json={
            "recipient_name": "Jordan",
            "recipient_email": "jordan@suppress.example.com",
            "company_name": "Suppress Co",
            "original_subject": "Collaboration Inquiry",
            "interval_days": 2,
            "auto_send_permitted": False,
        },
    )
    assert fu_resp.status_code == 201
    fu_id = fu_resp.json()["id"]

    # Opt-out suppresses active follow-up automatically
    client.post(
        "/api/outreach/opt-out",
        headers=headers,
        json={"email": "jordan@suppress.example.com", "reason": "bounce", "notes": "Hard bounce"},
    )
    followups = client.get("/api/followups", headers=headers).json()
    target = next(f for f in followups if f["id"] == fu_id)
    assert target["status"] == "suppressed"

    # API error handling checks: 404 on unknown ID, 422 on invalid email payload
    assert client.get("/api/inbox/999999", headers=headers).status_code == 404
    assert (
        client.post(
            "/api/followups",
            headers=headers,
            json={"recipient_email": "not-an-email", "original_subject": "Hi", "interval_days": 3},
        ).status_code
        == 422
    )
