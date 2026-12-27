"""Health and runtime capability check endpoint."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db
from app.integrations.ai_provider import get_ai_status

router = APIRouter(tags=["Health"])


@router.get("/health")
def health_check(db: Session = Depends(get_db)):
    settings = get_settings()
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    ai_status = get_ai_status()
    db_backend = "sqlite" if settings.database_url.startswith("sqlite") else "postgresql"
    return {
        "status": "healthy" if db_ok else "degraded",
        "app_name": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
        "allow_mock_mode": settings.effective_allow_mock_mode,
        "database": {"connected": db_ok, "backend": db_backend},
        "ai_mode": ai_status["mode"],
        "ai_status": ai_status,
        "gemini_model": settings.gemini_model if settings.has_gemini_key else None,
        "gmail_oauth_configured": settings.has_gmail_oauth,
        "google_redirect_uri": settings.google_redirect_uri,
        "microsoft_graph_configured": settings.has_microsoft_oauth,
        "frontend_url": settings.frontend_url,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
