"""
Simple username/password authentication with signed session tokens.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from typing import Any, Dict, Optional

from fastapi import Header, HTTPException, Request, status

from app.settings import get_settings


PBKDF2_ITERATIONS = 200_000


@dataclass(frozen=True)
class AuthenticatedUser:
    id: str
    username: str


def hash_password(password: str, salt: Optional[bytes] = None) -> str:
    import os

    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iterations, salt_hex, digest_hex = stored.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt, int(iterations)
        )
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64decode(raw: str) -> bytes:
    padding = "=" * (-len(raw) % 4)
    return base64.urlsafe_b64decode(raw + padding)


def create_token(user: AuthenticatedUser) -> str:
    settings = get_settings()
    payload = {
        "sub": user.id,
        "usr": user.username,
        "exp": int(time.time()) + int(settings.auth_token_ttl_seconds),
    }
    body = _b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signature = hmac.new(
        settings.auth_secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256
    ).hexdigest()
    return f"{body}.{signature}"


def decode_token(token: str) -> Optional[AuthenticatedUser]:
    if not token or "." not in token:
        return None
    body, signature = token.rsplit(".", 1)
    settings = get_settings()
    expected = hmac.new(
        settings.auth_secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(signature, expected):
        return None
    try:
        payload: Dict[str, Any] = json.loads(_b64decode(body).decode("utf-8"))
    except Exception:
        return None
    if int(payload.get("exp", 0)) < int(time.time()):
        return None
    user_id = str(payload.get("sub") or "")
    username = str(payload.get("usr") or "")
    if not user_id or not username:
        return None
    return AuthenticatedUser(id=user_id, username=username)


def extract_bearer_token(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    scheme, _, value = authorization.partition(" ")
    if scheme.lower() != "bearer" or not value.strip():
        return None
    return value.strip()


def authenticate_token(token: Optional[str]) -> Optional[AuthenticatedUser]:
    if not token:
        return None
    return decode_token(token)


async def get_current_user(
    request: Request,
    authorization: Optional[str] = Header(default=None),
) -> AuthenticatedUser:
    user = getattr(request.state, "user", None)
    if isinstance(user, AuthenticatedUser):
        return user
    user = authenticate_token(extract_bearer_token(authorization))
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user
