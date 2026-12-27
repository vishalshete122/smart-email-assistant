"""Tests for AI Reply Generator, hints, tone rewriting, editing, and approval enforcement."""

from tests.conftest import register_and_login


def test_reply_generation_improvement_and_approval_gate(client):
    headers = register_and_login(client)
    client.post(
        "/api/accounts/mock/connect",
        headers=headers,
        json={"email_address": "alex@demo.example.com", "seed_sample_emails": True},
    )

    # Generate reply using the canonical timeline hint example
    gen = client.post(
        "/api/replies/generate",
        headers=headers,
        json={
            "recipient_email": "marcus.vance@bluepeakclient.example.com",
            "original_subject": "Project Delivery Timeline",
            "original_body": "Can you complete the project by Friday?",
            "user_hint": "I need until Monday. Politely explain.",
            "tone": "professional",
        },
    )
    assert gen.status_code == 201
    draft = gen.json()
    assert draft["status"] == "draft"
    assert draft["approved_by_user"] is False
    assert "Monday" in draft["body"]
    assert draft["subject"].startswith("Re:")

    # Sending WITHOUT approval must be blocked (403)
    unapproved_send = client.post("/api/replies/send", headers=headers, json={"draft_id": draft["id"]})
    assert unapproved_send.status_code == 403

    # Improve actions: shorten, expand, grammar
    short = client.post(
        "/api/replies/improve",
        headers=headers,
        json={"draft_id": draft["id"], "action": "shorten", "tone": "concise"},
    )
    assert short.status_code == 200
    assert short.json()["tone"] == "concise"

    # Approve then edit -> editing must revoke approval until re-approved
    approved = client.post("/api/replies/approve", headers=headers, json={"draft_id": draft["id"]})
    assert approved.status_code == 200
    assert approved.json()["approved_by_user"] is True

    edited = client.put(
        f"/api/replies/drafts/{draft['id']}",
        headers=headers,
        json={"subject": "Re: Project Delivery Timeline", "body": "Hi Marcus,\n\nI can deliver by Monday.\n\nBest,\nAlex"},
    )
    assert edited.status_code == 200
    assert edited.json()["approved_by_user"] is False

    # Re-approve and send
    client.post("/api/replies/approve", headers=headers, json={"draft_id": draft["id"]})
    sent = client.post("/api/replies/send", headers=headers, json={"draft_id": draft["id"]})
    assert sent.status_code == 200
    assert sent.json()["status"] == "sent"
    assert sent.json()["delivery_mode"] == "mock_local"
