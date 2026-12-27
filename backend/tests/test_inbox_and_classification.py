"""Tests for Smart Inbox sync, deduplication, AI classification, HTML sanitization, and prompt-injection defense."""

from tests.conftest import register_and_login


def test_inbox_sync_deduplication_and_classification(client):
    headers = register_and_login(client)

    # Sync fails clearly before connecting any account
    no_acct = client.post("/api/inbox/sync", headers=headers, json={})
    assert no_acct.status_code == 400

    # Connect mock mailbox with sample seeding
    conn = client.post(
        "/api/accounts/mock/connect",
        headers=headers,
        json={"email_address": "alex@demo.example.com", "display_name": "Alex Demo", "seed_sample_emails": True},
    )
    assert conn.status_code == 200
    acct = conn.json()
    assert acct["is_mock"] is True
    assert "encrypted_access_token" not in acct

    # Re-syncing the same account must skip duplicates cleanly
    resync = client.post("/api/inbox/sync", headers=headers, json={})
    assert resync.status_code == 200
    assert resync.json()["synced_count"] == 0
    assert resync.json()["duplicates_skipped"] >= 5

    # Inspect classified inbox messages
    inbox = client.get("/api/inbox", headers=headers)
    assert inbox.status_code == 200
    data = inbox.json()
    assert data["has_demo_data"] is True
    counts = data["category_counts"]
    assert counts["IMPORTANT"] >= 2
    assert counts["NORMAL"] >= 1
    assert counts["LOW_PRIORITY"] >= 1
    assert counts["SUSPICIOUS"] >= 1

    # Verify prompt-injection + XSS email was sanitized AND flagged SUSPICIOUS
    suspicious_items = [m for m in data["items"] if m["category"] == "SUSPICIOUS"]
    assert len(suspicious_items) >= 1
    phish = suspicious_items[0]
    assert "<script>" not in phish["body_html_sanitized"].lower()
    assert any("prompt_injection" in flag for flag in phish["security_flags"])

    # Manual archive (no auto-delete)
    msg_id = data["items"][0]["id"]
    archived = client.patch(f"/api/inbox/{msg_id}", headers=headers, json={"is_archived": True})
    assert archived.status_code == 200
    assert archived.json()["is_archived"] is True

    # Excluded from default view, visible with include_archived=true
    default_list = client.get("/api/inbox", headers=headers).json()["items"]
    assert all(m["id"] != msg_id for m in default_list)
    with_arch = client.get("/api/inbox?include_archived=true", headers=headers).json()["items"]
    assert any(m["id"] == msg_id for m in with_arch)
