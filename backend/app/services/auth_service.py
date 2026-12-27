"""Authentication and user settings business logic."""

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.audit import log_audit_event
from app.core.security import create_access_token, hash_password, revoke_token, verify_password
from app.models.user import User, UserProfile
from app.schemas.auth import AuthTokenResponse, UserLoginRequest, UserRegisterRequest, UserResponse, UserSettingsUpdate


def register_user(db: Session, payload: UserRegisterRequest) -> AuthTokenResponse:
    normalized_email = payload.email.strip().lower()
    existing = db.query(User).filter(User.email == normalized_email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        )

    user = User(
        email=normalized_email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.flush()

    profile = UserProfile(user_id=user.id)
    db.add(profile)
    db.commit()
    db.refresh(user)

    log_audit_event(
        db,
        user_id=user.id,
        action="auth.register",
        resource_type="user",
        resource_id=str(user.id),
        details={"email": user.email},
    )

    token = create_access_token(user.id, user.email)
    return AuthTokenResponse(access_token=token, user=UserResponse.model_validate(user))


def authenticate_user(db: Session, payload: UserLoginRequest) -> AuthTokenResponse:
    normalized_email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == normalized_email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        log_audit_event(
            db,
            user_id=user.id if user else None,
            action="auth.login_failed",
            resource_type="user",
            status="denied",
            details={"email": normalized_email},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated.",
        )

    log_audit_event(
        db,
        user_id=user.id,
        action="auth.login",
        resource_type="user",
        resource_id=str(user.id),
    )
    token = create_access_token(user.id, user.email)
    return AuthTokenResponse(access_token=token, user=UserResponse.model_validate(user))


def logout_user(db: Session, user: User, token_payload: dict) -> dict:
    revoke_token(token_payload.get("jti", ""), token_payload.get("exp"))
    log_audit_event(
        db,
        user_id=user.id,
        action="auth.logout",
        resource_type="user",
        resource_id=str(user.id),
    )
    return {"message": "Successfully logged out."}


def update_user_settings(db: Session, user: User, payload: UserSettingsUpdate) -> UserResponse:
    user.daily_send_limit = payload.daily_send_limit
    user.auto_followup_send_enabled = payload.auto_followup_send_enabled
    db.commit()
    db.refresh(user)
    log_audit_event(
        db,
        user_id=user.id,
        action="user.settings_updated",
        resource_type="user",
        resource_id=str(user.id),
        details={
            "daily_send_limit": user.daily_send_limit,
            "auto_followup_send_enabled": user.auto_followup_send_enabled,
        },
    )
    return UserResponse.model_validate(user)
