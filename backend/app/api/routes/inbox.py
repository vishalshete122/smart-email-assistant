"""Smart Inbox management routes with pagination and full conversation threads."""

from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.inbox import (
    InboxClassifyRequest,
    InboxListResponse,
    InboxMessageResponse,
    InboxSyncRequest,
    InboxSyncResponse,
    InboxUpdateRequest,
    ThreadConversationResponse,
)
from app.services.inbox_service import (
    classify_inbox_messages,
    get_inbox_message,
    get_thread_conversation,
    list_inbox_messages,
    sync_inbox_for_account,
    update_inbox_message,
)

router = APIRouter(prefix="/inbox", tags=["Smart Inbox"])


@router.get("", response_model=InboxListResponse)
def get_inbox(
    category: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    include_archived: bool = Query(default=False),
    important_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_inbox_messages(
        db,
        current_user,
        category=category,
        search=search,
        include_archived=include_archived,
        important_only=important_only,
        page=page,
        page_size=page_size,
    )


@router.get("/threads/{thread_id}", response_model=ThreadConversationResponse)
def get_thread(
    thread_id: int,
    refresh: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_thread_conversation(db, current_user, thread_id, refresh_from_provider=refresh)


@router.get("/{message_id}", response_model=InboxMessageResponse)
def get_inbox_item(
    message_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_inbox_message(db, current_user, message_id)


@router.patch("/{message_id}", response_model=InboxMessageResponse)
def patch_inbox_item(
    message_id: int,
    payload: InboxUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return update_inbox_message(db, current_user, message_id, payload)


@router.post("/sync", response_model=InboxSyncResponse)
def sync_inbox(
    payload: InboxSyncRequest = InboxSyncRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return sync_inbox_for_account(db, current_user, payload)


@router.post("/classify", response_model=List[InboxMessageResponse])
def classify_inbox(
    payload: InboxClassifyRequest = InboxClassifyRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return classify_inbox_messages(db, current_user, payload)
