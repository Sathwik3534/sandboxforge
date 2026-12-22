"""Password hashing, JWT access tokens, rotating refresh tokens, CSRF."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Response

from app.core.config import get_settings

ACCESS_COOKIE = "sf_access"
REFRESH_COOKIE = "sf_refresh"
CSRF_COOKIE = "sf_csrf"
CSRF_HEADER = "x-csrf-token"

# OWASP-recommended argon2id parameters (m=19 MiB, t=2, p=1)
_hasher = PasswordHasher(time_cost=2, memory_cost=19 * 1024, parallelism=1)
# Constant-time-ish login for unknown users: verify against a dummy hash.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def create_access_token(user_id: uuid.UUID, role: str) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "role": role,
        "iss": s.jwt_issuer,
        "iat": now,
        "nbf": now,
        "exp": now + timedelta(seconds=s.access_ttl_s),
        "jti": secrets.token_hex(8),
        "typ": "access",
    }
    return jwt.encode(payload, s.jwt_secret, algorithm="HS256")


def decode_access_token(token: str) -> dict[str, Any] | None:
    s = get_settings()
    try:
        data: dict[str, Any] = jwt.decode(
            token,
            s.jwt_secret,
            algorithms=["HS256"],
            issuer=s.jwt_issuer,
            options={"require": ["exp", "sub", "iss", "typ"]},
        )
    except jwt.PyJWTError:
        return None
    return data if data.get("typ") == "access" else None


def new_refresh_token() -> tuple[str, str]:
    raw = secrets.token_urlsafe(48)
    return raw, hash_token(raw)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def csrf_matches(cookie: str | None, header: str | None) -> bool:
    return bool(cookie and header) and hmac.compare_digest((cookie or "").encode(), (header or "").encode())


def set_auth_cookies(resp: Response, access: str, refresh: str) -> None:
    s = get_settings()
    common: dict[str, Any] = {"secure": s.cookie_secure, "samesite": "lax", "domain": s.cookie_domain}
    resp.set_cookie(ACCESS_COOKIE, access, max_age=s.access_ttl_s, httponly=True, path="/", **common)
    # refresh cookie is only ever sent to the auth endpoints
    resp.set_cookie(
        REFRESH_COOKIE,
        refresh,
        max_age=s.refresh_ttl_s,
        httponly=True,
        path=f"{s.cookie_path_prefix}/auth",
        **common,
    )
    resp.set_cookie(
        CSRF_COOKIE, new_csrf_token(), max_age=s.refresh_ttl_s, httponly=False, path="/", **common
    )


def clear_auth_cookies(resp: Response) -> None:
    s = get_settings()
    for name, path in (
        (ACCESS_COOKIE, "/"),
        (REFRESH_COOKIE, f"{s.cookie_path_prefix}/auth"),
        (CSRF_COOKIE, "/"),
    ):
        resp.delete_cookie(name, path=path, domain=s.cookie_domain)
