"""Follow-up tracking, AI draft suggestion, reply detection, and approval-gated send routes."""

from typing import List

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.followup import FollowUpCreateRequest, FollowUpResponse, FollowUpUpdateRequest
from app.services.followup_service import (
    cancel_followup,
    check_replies_and_update_status,
    create_followup,
    list_followups,
    send_followup,
    suggest_followup_draft,
    update_followup,
)

router = APIRouter(prefix="/followups", tags=["Follow-ups"])


@router.get("", response_model=List[FollowUpResponse])
def get_followups(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_followups(db, current_user)


@router.post("", response_model=FollowUpResponse, status_code=status.HTTP_201_CREATED)
def add_followup(
    payload: FollowUpCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return create_followup(db, current_user, payload)


@router.put("/{followup_id}", response_model=FollowUpResponse)
def modify_followup(
    followup_id: int,
    payload: FollowUpUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return update_followup(db, current_user, followup_id, payload)


@router.post("/{followup_id}/suggest", response_model=FollowUpResponse)
def regenerate_followup_suggestion(
    followup_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return suggest_followup_draft(db, current_user, followup_id)


@router.post("/{followup_id}/cancel", response_model=FollowUpResponse)
def cancel_single_followup(
    followup_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return cancel_followup(db, current_user, followup_id)


@router.post("/{followup_id}/send", response_model=FollowUpResponse)
def dispatch_followup(
    followup_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return send_followup(db, current_user, followup_id)


@router.post("/check-replies")
def run_reply_detection(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return check_replies_and_update_status(db, current_user)
