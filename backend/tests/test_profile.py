"""Tests for user profile update and resume upload."""

from tests.conftest import register_and_login


def test_profile_update_and_resume_upload(client):
    headers = register_and_login(client)

    get_resp = client.get("/api/profile", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["objective"] == "find_job"

    update_resp = client.put(
        "/api/profile",
        headers=headers,
        json={
            "full_name": "Alex Morgan",
            "headline": "Full-Stack Python & React Engineer",
            "skills": ["Python", "FastAPI", "React", "TypeScript", "SQL"],
            "experience": "Built SaaS analytics and AI workflow platforms for 4 years.",
            "education": "B.S. in Computer Science",
            "professional_domain": "Software Engineering",
            "target_job_roles": ["Senior Full-Stack Engineer", "AI Product Engineer"],
            "freelance_services": ["MVP Development", "AI Workflow Automation"],
            "portfolio_url": "https://alexmorgan.example.com",
            "linkedin_url": "https://linkedin.com/in/alexmorgan-example",
            "objective": "find_freelance_clients",
        },
    )
    assert update_resp.status_code == 200
    profile = update_resp.json()
    assert profile["headline"] == "Full-Stack Python & React Engineer"
    assert "FastAPI" in profile["skills"]
    assert profile["objective"] == "find_freelance_clients"

    # Upload a plain-text resume
    resume_resp = client.post(
        "/api/profile/resume",
        headers=headers,
        files={"file": ("alex_resume.txt", b"Alex Morgan - FastAPI & React Specialist", "text/plain")},
    )
    assert resume_resp.status_code == 200
    assert resume_resp.json()["resume_filename"] == "alex_resume.txt"
    assert "FastAPI" in resume_resp.json()["resume_excerpt"]

    # Reject unsupported executable extension
    bad_file = client.post(
        "/api/profile/resume",
        headers=headers,
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
    )
    assert bad_file.status_code == 400
