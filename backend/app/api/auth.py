from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError

from app.api.deps import DB, CurrentUser, RedisDep
from app.core.config import get_settings
from app.core.security import (
    REFRESH_COOKIE,
    clear_auth_cookies,
    create_access_token,
    hash_password,
    hash_token,
    needs_rehash,
    new_refresh_token,
    set_auth_cookies,
    verify_password,
)
from app.models import RefreshToken, User
from app.schemas import LoginIn, SignupIn, UserOut
from app.services.ratelimit import client_ip, enforce

router = APIRouter(prefix="/auth", tags=["auth"])


async def _issue(db: DB, resp: Response, user: User, family: uuid.UUID | None = None) -> None:
    s = get_settings()
    raw, digest = new_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            family_id=family or uuid.uuid4(),
            token_hash=digest,
            expires_at=datetime.now(UTC) + timedelta(seconds=s.refresh_ttl_s),
        )
    )
    await db.commit()
    set_auth_cookies(resp, create_access_token(user.id, user.role), raw)


@router.post("/signup", response_model=UserOut, status_code=201)
async def signup(body: SignupIn, request: Request, response: Response, db: DB, r: RedisDep) -> User:
    await enforce(r, f"auth:ip:{client_ip(request)}", get_settings().auth_rate_per_min, what="auth attempts")
    exists = await db.scalar(
        select(User.id).where(
            or_(User.email == body.email.lower(), func.lower(User.username) == body.username.lower())
        )
    )
    if exists:
        raise HTTPException(409, "Email or username already taken")
    user = User(email=body.email.lower(), username=body.username, password_hash=hash_password(body.password))
    db.add(user)
    try:
        await db.flush()
    except IntegrityError as exc:  # lost a race with an identical signup
        raise HTTPException(409, "Email or username already taken") from exc
    await _issue(db, response, user)
    return user


@router.post("/login", response_model=UserOut)
async def login(body: LoginIn, request: Request, response: Response, db: DB, r: RedisDep) -> User:
    s = get_settings()
    ident = body.login.strip()
    # throttle per IP and per account to slow credential stuffing / brute force
    await enforce(r, f"auth:ip:{client_ip(request)}", s.auth_rate_per_min, what="login attempts")
    await enforce(r, f"auth:acct:{ident.lower()}", s.auth_rate_per_min, what="login attempts")
    user = await db.scalar(select(User).where(or_(User.email == ident.lower(), User.username == ident)))
    if not verify_password(user.password_hash if user else None, body.password) or user is None:
        raise HTTPException(401, "Invalid credentials")
    if not user.is_active:
        raise HTTPException(403, "Account disabled")
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    await _issue(db, response, user)
    return user


@router.post("/refresh", response_model=UserOut)
async def refresh(request: Request, response: Response, db: DB) -> User:
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        raise HTTPException(401, "No refresh token")
    tok = await db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw)))
    now = datetime.now(UTC)
    if tok is None:
        raise HTTPException(401, "Invalid refresh token")
    # Atomic claim: of several parallel requests with one token, only the first may rotate it.
    claimed = await db.scalar(
        update(RefreshToken)
        .where(RefreshToken.id == tok.id, RefreshToken.used_at.is_(None), RefreshToken.revoked.is_(False))
        .values(used_at=now)
        .returning(RefreshToken.id)
    )
    if claimed is None:
        # Reuse of a rotated token => likely theft. Kill the whole session family.
        await db.execute(
            update(RefreshToken).where(RefreshToken.family_id == tok.family_id).values(revoked=True)
        )
        await db.commit()
        clear_auth_cookies(response)
        raise HTTPException(401, "Refresh token reuse detected; session revoked")
    if _aware(tok.expires_at) < now:
        raise HTTPException(401, "Refresh token expired")
    user = await db.get(User, tok.user_id)
    if user is None or not user.is_active:
        raise HTTPException(401, "Invalid refresh token")
    await _issue(db, response, user, family=tok.family_id)
    return user


@router.post("/logout", status_code=204)
async def logout(request: Request, response: Response, db: DB) -> Response:
    raw = request.cookies.get(REFRESH_COOKIE)
    if raw:
        tok = await db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw)))
        if tok:
            await db.execute(
                update(RefreshToken).where(RefreshToken.family_id == tok.family_id).values(revoked=True)
            )
            await db.commit()
    resp = Response(status_code=204)
    clear_auth_cookies(resp)
    return resp


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser) -> User:
    return user


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
