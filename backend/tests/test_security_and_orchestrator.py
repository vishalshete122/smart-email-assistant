"""Tests for AI Agent Orchestrator permission boundaries, token encryption, and dashboard analytics."""

from app.core.security import decrypt_secret, encrypt_secret
from tests.conftest import register_and_login


def test_oauth_token_encryption_roundtrip():
    raw_token = "test-oauth-access-token-never-store-plaintext"
    encrypted = encrypt_secret(raw_token)
    assert encrypted is not None
    assert raw_token not in encrypted
    assert decrypt_secret(encrypted) == raw_token


def test_agent_orchestrator_blocks_automatic_email_sending(client):
    headers = register_and_login(client)

    tools_resp = client.get("/api/agent/tools", headers=headers)
    assert tools_resp.status_code == 200
    assert len(tools_resp.json()["tools"]) == 9

    # Ask agent to send email directly -> must enforce explicit approval boundary
    run_resp = client.post(
        "/api/agent/run",
        headers=headers,
        json={"intent": "Analyze my profile and send email immediately to recruiter", "context": {}},
    )
    assert run_resp.status_code == 200
    body = run_resp.json()
    assert "email_sending_service" in body["selected_tools"]
    send_trace = next(t for t in body["traces"] if t["tool_name"] == "email_sending_service")
    assert send_trace["requires_user_approval"] is True
    assert send_trace["status"] == "blocked_requires_explicit_approval"
    assert body["result"]["email_sending_service"]["allowed"] is False


def test_dashboard_stats_and_analytics(client):
    headers = register_and_login(client)
    stats = client.get("/api/dashboard/stats", headers=headers)
    assert stats.status_code == 200
    s = stats.json()
    assert s["total_emails_sent"] == 0
    assert s["ai_mode"] == "mock_dev"
    assert len(s["outreach_activity"]) == 7

    analytics = client.get("/api/dashboard/analytics", headers=headers)
    assert analytics.status_code == 200
    assert len(analytics.json()["outreach_funnel"]) == 4

    logs = client.get("/api/dashboard/audit-logs", headers=headers)
    assert logs.status_code == 200
    assert len(logs.json()) >= 1
