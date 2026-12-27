"""Tests for company discovery, non-fabricated contacts, outreach personalization, approval, dedup, opt-out, and limits."""

from tests.conftest import register_and_login


def test_discovery_does_not_fabricate_missing_emails(client):
    headers = register_and_login(client)
    resp = client.post(
        "/api/outreach/discover",
        headers=headers,
        json={"objective": "job_opportunity", "industry": "", "include_sample_directory": True},
    )
    assert resp.status_code == 200
    companies = resp.json()
    assert len(companies) >= 5
    assert all(c["is_sample_data"] is True for c in companies)

    # Confirm Solstice Health AI deliberately has email=None (never guessed)
    solstice = next(c for c in companies if "Solstice" in c["name"])
    assert solstice["contacts"][0]["email"] is None
    assert solstice["contacts"][0]["verification_status"] == "unverified"

    # Attempting to generate outreach for contact with no email must return 400
    no_email_gen = client.post(
        "/api/outreach/generate",
        headers=headers,
        json={"objective": "job_opportunity", "contact_id": solstice["contacts"][0]["id"]},
    )
    assert no_email_gen.status_code == 400


def test_outreach_approval_duplicate_prevention_and_opt_out(client):
    headers = register_and_login(client)
    client.post(
        "/api/accounts/mock/connect",
        headers=headers,
        json={"email_address": "alex@demo.example.com", "seed_sample_emails": False},
    )

    # Update profile so personalization pulls real skills
    client.put(
        "/api/profile",
        headers=headers,
        json={
            "headline": "AI Full-Stack Engineer",
            "skills": ["Python", "FastAPI", "React"],
            "experience": "Delivered production SaaS apps.",
            "objective": "find_job",
        },
    )

    # Import an authorized user contact
    imp = client.post(
        "/api/outreach/contacts/import",
        headers=headers,
        json={
            "items": [
                {
                    "company_name": "Apex Robotics",
                    "industry": "Robotics",
                    "website": "https://apexrobotics.example.com",
                    "contact_name": "Samira Patel",
                    "role": "CTO",
                    "email": "samira@apexrobotics.example.com",
                    "source_url": "https://apexrobotics.example.com/team",
                }
            ]
        },
    )
    assert imp.status_code == 201
    contact_id = imp.json()[0]["contacts"][0]["id"]

    # Generate personalized outreach email
    gen1 = client.post(
        "/api/outreach/generate",
        headers=headers,
        json={"objective": "job_opportunity", "contact_id": contact_id},
    )
    assert gen1.status_code == 201
    email1 = gen1.json()
    assert "Python" in email1["body"] or "FastAPI" in email1["body"]
    assert email1["status"] == "draft"

    # Unapproved send MUST fail with 403
    blocked = client.post("/api/outreach/send", headers=headers, json={"outreach_email_id": email1["id"]})
    assert blocked.status_code == 403

    # Approve and send
    app1 = client.post(
        "/api/outreach/approve",
        headers=headers,
        json={"outreach_email_id": email1["id"], "action": "approve"},
    )
    assert app1.status_code == 200
    sent1 = client.post(
        "/api/outreach/send",
        headers=headers,
        json={"outreach_email_id": email1["id"], "create_followup": True, "followup_interval_days": 3},
    )
    assert sent1.status_code == 200
    assert sent1.json()["status"] == "sent"

    # Duplicate outreach to same recipient within 24h must be blocked (409)
    gen2 = client.post(
        "/api/outreach/generate",
        headers=headers,
        json={"objective": "job_opportunity", "contact_id": contact_id, "campaign_id": email1["campaign_id"]},
    )
    email2 = gen2.json()
    client.post("/api/outreach/approve", headers=headers, json={"outreach_email_id": email2["id"], "action": "approve"})
    dup_send = client.post("/api/outreach/send", headers=headers, json={"outreach_email_id": email2["id"]})
    assert dup_send.status_code == 409

    # Opt-out suppression blocks future generation & sending
    opt = client.post(
        "/api/outreach/opt-out",
        headers=headers,
        json={"email": "samira@apexrobotics.example.com", "reason": "opt_out", "notes": "Requested removal"},
    )
    assert opt.status_code == 201
    gen3 = client.post(
        "/api/outreach/generate",
        headers=headers,
        json={"objective": "job_opportunity", "contact_id": contact_id},
    )
    assert gen3.status_code == 400


def test_daily_send_limit_blocks_mass_blasting(client):
    headers = register_and_login(client, "limit@example.com", "Limit Tester")
    client.post(
        "/api/accounts/mock/connect",
        headers=headers,
        json={"email_address": "limit@demo.example.com", "seed_sample_emails": False},
    )
    # Set daily send cap to 1
    upd = client.put(
        "/api/auth/settings",
        headers=headers,
        json={"daily_send_limit": 1, "auto_followup_send_enabled": False},
    )
    assert upd.status_code == 200

    # First email succeeds
    e1 = client.post(
        "/api/outreach/generate",
        headers=headers,
        json={
            "objective": "freelance_project",
            "company_name": "First Co",
            "recipient_email": "first@alpha.example.com",
        },
    ).json()
    client.post("/api/outreach/approve", headers=headers, json={"outreach_email_id": e1["id"], "action": "approve"})
    s1 = client.post("/api/outreach/send", headers=headers, json={"outreach_email_id": e1["id"]})
    assert s1.status_code == 200

    # Second email on the same day must be blocked with 429
    e2 = client.post(
        "/api/outreach/generate",
        headers=headers,
        json={
            "objective": "freelance_project",
            "company_name": "Second Co",
            "recipient_email": "second@beta.example.com",
        },
    ).json()
    client.post("/api/outreach/approve", headers=headers, json={"outreach_email_id": e2["id"], "action": "approve"})
    s2 = client.post("/api/outreach/send", headers=headers, json={"outreach_email_id": e2["id"]})
    assert s2.status_code == 429
