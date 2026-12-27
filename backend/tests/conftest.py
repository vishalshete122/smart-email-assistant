"""Pytest fixtures providing isolated in-memory SQLite database and FastAPI TestClient."""

import os
import tempfile
from pathlib import Path

# Configure isolated test environment BEFORE importing app modules so tests NEVER touch live .env or live SQLite DB
os.environ["APP_ENV"] = "test"
os.environ["AI_PROVIDER"] = "mock"
os.environ["ALLOW_MOCK_MODE"] = "true"
os.environ["ENABLE_BACKGROUND_SCHEDULER"] = "false"
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET"] = "test-only-smart-email-assistant-secret-key-32-chars-minimum"
os.environ["SECRET_KEY"] = "test-only-smart-email-assistant-secret-key-32-chars-minimum"
os.environ["GEMINI_API_KEY"] = ""
os.environ["GOOGLE_CLIENT_ID"] = ""
os.environ["GOOGLE_CLIENT_SECRET"] = ""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.init_db import init_db
from app.database.session import Base, get_db
from app.main import create_app


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _pragma(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    init_db(bind_engine=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client(db_session, tmp_path):
    os.environ["UPLOADS_DIR"] = str(tmp_path / "uploads")
    from app.core.config import get_settings

    get_settings.cache_clear()
    app = create_app(db_engine=db_session.get_bind())

    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client


def register_and_login(client: TestClient, email: str = "alex@example.com", name: str = "Alex Morgan") -> dict:
    resp = client.post(
        "/api/auth/register",
        json={"full_name": name, "email": email, "password": "StrongPassword123!"},
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
