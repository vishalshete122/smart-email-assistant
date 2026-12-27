"""AI Professional Reply Generator routes."""

from typing import List

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.reply import (
    ApproveReplyRequest,
    GenerateReplyRequest,
    ImproveReplyRequest,
    ReplyDraftResponse,
    SendReplyRequest,
    UpdateReplyDraftRequest,
)
from app.services.reply_service import (
    approve_reply_draft,
    generate_reply_draft,
    improve_reply_draft,
    list_reply_drafts,
    send_reply_draft,
    update_reply_draft,
)

router = APIRouter(prefix="/replies", tags=["AI Reply Assistant"])


@router.get("/drafts", response_model=List[ReplyDraftResponse])
def get_reply_drafts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_reply_drafts(db, current_user)


@router.post("/generate", response_model=ReplyDraftResponse, status_code=status.HTTP_201_CREATED)
def generate_reply(
    payload: GenerateReplyRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return generate_reply_draft(db, current_user, payload)


@router.post("/improve", response_model=ReplyDraftResponse)
def improve_reply(
    payload: ImproveReplyRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return improve_reply_draft(db, current_user, payload)


@router.put("/drafts/{draft_id}", response_model=ReplyDraftResponse)
def edit_reply_draft(
    draft_id: int,
    payload: UpdateReplyDraftRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return update_reply_draft(db, current_user, draft_id, payload)


@router.post("/approve", response_model=ReplyDraftResponse)
def approve_reply(
    payload: ApproveReplyRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return approve_reply_draft(db, current_user, payload)


@router.post("/send", response_model=ReplyDraftResponse)
def send_reply(
    payload: SendReplyRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return send_reply_draft(db, current_user, payload)
