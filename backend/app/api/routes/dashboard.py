"""Dashboard statistics, email analytics, and audit log routes."""

from typing import List

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.dashboard import AnalyticsResponse, AuditLogResponse, DashboardStatsResponse
from app.services.dashboard_service import get_analytics, get_audit_logs, get_dashboard_stats

router = APIRouter(prefix="/dashboard", tags=["Dashboard & Analytics"])


@router.get("/stats", response_model=DashboardStatsResponse)
def dashboard_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_dashboard_stats(db, current_user)


@router.get("/analytics", response_model=AnalyticsResponse)
def email_analytics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_analytics(db, current_user)


@router.get("/audit-logs", response_model=List[AuditLogResponse])
def audit_logs(
    limit: int = Query(default=40, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_audit_logs(db, current_user, limit=limit)
