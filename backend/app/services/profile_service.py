"""User professional profile and resume management service."""

import re
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.audit import log_audit_event
from app.core.config import get_settings
from app.models.user import User, UserProfile
from app.schemas.profile import UserProfileResponse, UserProfileUpdate

ALLOWED_RESUME_EXTENSIONS = {".pdf", ".txt", ".md", ".doc", ".docx"}
MAX_RESUME_BYTES = 5 * 1024 * 1024  # 5 MB


def _ensure_profile(db: Session, user: User) -> UserProfile:
    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    if not profile:
        profile = UserProfile(user_id=user.id)
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


def _to_response(user: User, profile: UserProfile) -> UserProfileResponse:
    return UserProfileResponse(
        id=profile.id,
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        headline=profile.headline,
        skills=list(profile.skills or []),
        experience=profile.experience,
        education=profile.education,
        professional_domain=profile.professional_domain,
        target_job_roles=list(profile.target_job_roles or []),
        freelance_services=list(profile.freelance_services or []),
        portfolio_url=profile.portfolio_url,
        linkedin_url=profile.linkedin_url,
        objective=profile.objective,
        resume_filename=profile.resume_filename,
        resume_excerpt=profile.resume_excerpt,
        updated_at=profile.updated_at,
    )


def get_profile(db: Session, user: User) -> UserProfileResponse:
    profile = _ensure_profile(db, user)
    return _to_response(user, profile)


def update_profile(db: Session, user: User, payload: UserProfileUpdate) -> UserProfileResponse:
    profile = _ensure_profile(db, user)
    if payload.full_name:
        user.full_name = payload.full_name.strip()

    profile.headline = payload.headline.strip()
    profile.skills = [s.strip() for s in payload.skills if s.strip()][:50]
    profile.experience = payload.experience.strip()
    profile.education = payload.education.strip()
    profile.professional_domain = payload.professional_domain.strip()
    profile.target_job_roles = [r.strip() for r in payload.target_job_roles if r.strip()][:20]
    profile.freelance_services = [s.strip() for s in payload.freelance_services if s.strip()][:20]
    profile.portfolio_url = payload.portfolio_url.strip()
    profile.linkedin_url = payload.linkedin_url.strip()
    profile.objective = payload.objective

    db.commit()
    db.refresh(profile)
    db.refresh(user)

    log_audit_event(
        db,
        user_id=user.id,
        action="profile.updated",
        resource_type="user_profile",
        resource_id=str(profile.id),
        details={"objective": profile.objective, "skills_count": len(profile.skills)},
    )
    return _to_response(user, profile)


async def upload_resume(db: Session, user: User, file: UploadFile) -> UserProfileResponse:
    profile = _ensure_profile(db, user)
    original_name = (file.filename or "resume.txt").strip()
    suffix = Path(original_name).suffix.lower()
    if suffix not in ALLOWED_RESUME_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported resume file type '{suffix}'. Allowed: {', '.join(sorted(ALLOWED_RESUME_EXTENSIONS))}.",
        )

    content = await file.read()
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if len(content) > MAX_RESUME_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Resume file exceeds the 5 MB limit.",
        )

    settings = get_settings()
    upload_dir = Path(settings.uploads_dir) / f"user_{user.id}"
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(original_name).stem)[:60] or "resume"
    stored_path = upload_dir / f"{safe_stem}{suffix}"
    stored_path.write_bytes(content)

    excerpt = ""
    if suffix in {".txt", ".md"}:
        excerpt = content.decode("utf-8", errors="replace").strip()[:1500]
    else:
        excerpt = f"Uploaded file '{original_name}' ({len(content):,} bytes) attached for reference."

    profile.resume_filename = original_name
    profile.resume_path = str(stored_path)
    profile.resume_excerpt = excerpt
    db.commit()
    db.refresh(profile)

    log_audit_event(
        db,
        user_id=user.id,
        action="profile.resume_uploaded",
        resource_type="user_profile",
        resource_id=str(profile.id),
        details={"filename": original_name, "bytes": len(content)},
    )
    return _to_response(user, profile)
