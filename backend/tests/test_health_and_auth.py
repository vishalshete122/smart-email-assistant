"""Tests for health check, authentication, logout revocation, and user isolation."""

from tests.conftest import register_and_login


def test_health_endpoint(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "healthy"
    assert body["ai_mode"] == "mock_dev"
    assert body["database"]["connected"] is True


def test_register_login_and_logout_revocation(client):
    reg = client.post(
        "/api/auth/register",
        json={"full_name": "Jordan Lee", "email": "jordan@example.com", "password": "SecurePassword99!"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Duplicate email returns 409
    dup = client.post(
        "/api/auth/register",
        json={"full_name": "Jordan Lee", "email": "jordan@example.com", "password": "SecurePassword99!"},
    )
    assert dup.status_code == 409

    # Wrong password returns 401
    bad_login = client.post(
        "/api/auth/login",
        json={"email": "jordan@example.com", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    # Valid login works
    good_login = client.post(
        "/api/auth/login",
        json={"email": "jordan@example.com", "password": "SecurePassword99!"},
    )
    assert good_login.status_code == 200

    # Logout revokes current token
    me_before = client.get("/api/auth/me", headers=headers)
    assert me_before.status_code == 200
    logout = client.post("/api/auth/logout", headers=headers)
    assert logout.status_code == 200

    me_after = client.get("/api/auth/me", headers=headers)
    assert me_after.status_code == 401


def test_user_data_isolation(client):
    headers_a = register_and_login(client, "usera@example.com", "User A")
    headers_b = register_and_login(client, "userb@example.com", "User B")

    # User A creates an outreach draft
    draft = client.post(
        "/api/outreach/generate",
        headers=headers_a,
        json={
            "objective": "job_opportunity",
            "company_name": "Private Corp",
            "recipient_email": "hiring@privatecorp.example.com",
        },
    )
    assert draft.status_code == 201
    email_id = draft.json()["id"]

    # User B cannot approve or view User A's outreach email
    forbidden = client.post(
        "/api/outreach/approve",
        headers=headers_b,
        json={"outreach_email_id": email_id, "action": "approve"},
    )
    assert forbidden.status_code == 404
    campaigns_b = client.get("/api/outreach/campaigns", headers=headers_b)
    assert campaigns_b.status_code == 200
    assert campaigns_b.json() == []
