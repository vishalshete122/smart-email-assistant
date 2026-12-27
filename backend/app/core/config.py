"""Application settings loaded from environment variables (real-integration mode by default)."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Typed runtime configuration with real-integration defaults."""

    app_name: str = "Smart Email Assistant"
    app_version: str = "2.0.0"
    app_env: str = "development"
    debug: bool = True
    api_v1_prefix: str = "/api"

    # Security & JWT (accepts JWT_SECRET primarily, or legacy SECRET_KEY)
    jwt_secret: str = Field(
        default="dev-only-change-me-smart-email-assistant-jwt-secret-2026",
        validation_alias=AliasChoices("JWT_SECRET", "SECRET_KEY"),
    )
    token_encryption_key: str = ""
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440
    frontend_url: str = "http://localhost:5173"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Database (SQLite default, PostgreSQL-compatible URL accepted)
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'smart_email_assistant.db').as_posix()}"

    # Developer Mock Mode (OFF by default; real integrations are the default experience)
    allow_mock_mode: bool = False

    # AI Provider (gemini by default; mock only permitted when allow_mock_mode=true or app_env=test)
    ai_provider: str = "gemini"
    gemini_api_key: str = ""
    # Current Google Gemini Flash model with Free Tier support (configurable via GEMINI_MODEL)
    gemini_model: str = "gemini-3.8-flash"

    # Gmail OAuth 2.0 (minimum scopes requested dynamically)
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/accounts/gmail/callback"

    # Microsoft Graph (architecture ready for future OAuth wiring)
    microsoft_client_id: str = ""
    microsoft_client_secret: str = ""
    microsoft_tenant_id: str = "common"
    microsoft_redirect_uri: str = "http://localhost:8000/api/accounts/microsoft/callback"

    # Guardrails & Background Scheduler
    daily_outreach_send_limit: int = 25
    rate_limit_requests_per_minute: int = 120
    enable_background_scheduler: bool = True
    scheduler_interval_minutes: int = 15
    uploads_dir: str = str(BACKEND_DIR / "uploads")

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    @property
    def secret_key(self) -> str:
        """Backwards-compatible alias for jwt_secret."""
        return self.jwt_secret

    @property
    def effective_allow_mock_mode(self) -> bool:
        """Mock mode is strictly opt-in for developer testing or automated pytest runs."""
        return bool(self.allow_mock_mode or self.app_env == "test")

    @property
    def cors_origin_list(self) -> List[str]:
        origins = [origin.strip().rstrip("/") for origin in self.cors_origins.split(",") if origin.strip()]
        fe = (self.frontend_url or "").strip().rstrip("/")
        if fe and fe not in origins:
            origins.append(fe)
        return origins

    @property
    def has_gemini_key(self) -> bool:
        key = (self.gemini_api_key or "").strip()
        return bool(key) and not key.startswith("CHANGE_ME") and not key.startswith("your_") and len(key) >= 16

    @property
    def has_gmail_oauth(self) -> bool:
        cid = (self.google_client_id or "").strip()
        csec = (self.google_client_secret or "").strip()
        return bool(
            cid
            and csec
            and not cid.startswith("CHANGE_ME")
            and not cid.startswith("your_")
            and not csec.startswith("CHANGE_ME")
            and not csec.startswith("your_")
        )

    @property
    def has_microsoft_oauth(self) -> bool:
        cid = (self.microsoft_client_id or "").strip()
        csec = (self.microsoft_client_secret or "").strip()
        return bool(
            cid
            and csec
            and not cid.startswith("CHANGE_ME")
            and not cid.startswith("your_")
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
