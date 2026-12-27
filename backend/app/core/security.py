"""Cryptographic helpers for password hashing, JWT auth, and OAuth token encryption."""

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import jwt
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32

# In-memory revoked token JTI store for local single-process logout support
_REVOKED_JTIS: Dict[str, datetime] = {}


def hash_password(password: str) -> str:
    """Hash a password with a per-user random salt using memory-hard scrypt."""
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
    )
    return (
        f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}$"
        f"{base64.urlsafe_b64encode(salt).decode('ascii')}$"
        f"{base64.urlsafe_b64encode(derived).decode('ascii')}"
    )


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a stored scrypt hash in constant time."""
    try:
        scheme, n_str, r_str, p_str, salt_b64, hash_b64 = stored_hash.split("$")
        if scheme != "scrypt":
            return False
        salt = base64.urlsafe_b64decode(salt_b64.encode("ascii"))
        expected = base64.urlsafe_b64decode(hash_b64.encode("ascii"))
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_str),
            r=int(r_str),
            p=int(p_str),
            dklen=len(expected),
        )
        return hmac.compare_digest(derived, expected)
    except Exception:
        return False


def create_access_token(user_id: int, email: str, expires_delta: Optional[timedelta] = None) -> str:
    """Create a signed JWT access token with unique jti for revocation support."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=settings.access_token_expire_minutes))
    payload: Dict[str, Any] = {
        "sub": str(user_id),
        "email": email,
        "jti": secrets.token_urlsafe(16),
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "type": "access",
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> Optional[Dict[str, Any]]:
    """Decode and validate a JWT access token, checking revocation status."""
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
        if payload.get("type") != "access":
            return None
        jti = payload.get("jti")
        if jti and is_token_revoked(jti):
            return None
        return payload
    except jwt.PyJWTError:
        return None


def revoke_token(jti: str, exp_timestamp: Optional[int] = None) -> None:
    """Mark a JWT ID as revoked until its expiration time."""
    if not jti:
        return
    exp_dt = (
        datetime.fromtimestamp(exp_timestamp, tz=timezone.utc)
        if exp_timestamp
        else datetime.now(timezone.utc) + timedelta(days=1)
    )
    _REVOKED_JTIS[jti] = exp_dt
    _prune_revoked_tokens()


def is_token_revoked(jti: str) -> bool:
    _prune_revoked_tokens()
    return jti in _REVOKED_JTIS


def _prune_revoked_tokens() -> None:
    now = datetime.now(timezone.utc)
    expired = [k for k, v in _REVOKED_JTIS.items() if v <= now]
    for k in expired:
        _REVOKED_JTIS.pop(k, None)


def _get_fernet() -> Fernet:
    """Derive a deterministic valid Fernet key from TOKEN_ENCRYPTION_KEY or SECRET_KEY."""
    settings = get_settings()
    raw = (settings.token_encryption_key or "").strip()
    if raw and not raw.startswith("CHANGE_ME"):
        try:
            return Fernet(raw.encode("utf-8"))
        except Exception:
            pass
    digest = hashlib.sha256(settings.secret_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(plaintext: Optional[str]) -> Optional[str]:
    """Encrypt OAuth access/refresh tokens before persisting in the database."""
    if not plaintext:
        return None
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_secret(ciphertext: Optional[str]) -> Optional[str]:
    """Decrypt a stored OAuth token for server-side provider calls only."""
    if not ciphertext:
        return None
    try:
        return _get_fernet().decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except InvalidToken:
        return None
