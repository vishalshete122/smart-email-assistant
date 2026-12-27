"""User professional profile and resume upload routes."""

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.profile import UserProfileResponse, UserProfileUpdate
from app.services.profile_service import get_profile, update_profile, upload_resume

router = APIRouter(prefix="/profile", tags=["Profile"])


@router.get("", response_model=UserProfileResponse)
def read_profile(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return get_profile(db, current_user)


@router.put("", response_model=UserProfileResponse)
def save_profile(
    payload: UserProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return update_profile(db, current_user, payload)


@router.post("/resume", response_model=UserProfileResponse)
async def upload_user_resume(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return await upload_resume(db, current_user, file)
