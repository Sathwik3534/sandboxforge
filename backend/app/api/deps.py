from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.redis import get_redis
from app.core.security import ACCESS_COOKIE, decode_access_token
from app.models import AuditLog, User
from app.services.ratelimit import client_ip

DB = Annotated[AsyncSession, Depends(get_db)]


def redis_dep() -> Redis:
    return get_redis()


RedisDep = Annotated[Redis, Depends(redis_dep)]


def _token_from(request: Request) -> str | None:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return request.cookies.get(ACCESS_COOKIE)


async def current_user_optional(request: Request, db: DB) -> User | None:
    token = _token_from(request)
    if not token:
        return None
    claims = decode_access_token(token)
    if not claims:
        return None
    try:
        uid = uuid.UUID(claims["sub"])
    except (ValueError, KeyError):
        return None
    user = await db.get(User, uid)
    if user is None or not user.is_active:
        return None
    return user


async def current_user(user: Annotated[User | None, Depends(current_user_optional)]) -> User:
    if user is None:
        raise HTTPException(401, "Not authenticated")
    return user


async def require_admin(user: Annotated[User, Depends(current_user)]) -> User:
    if not user.is_admin:
        raise HTTPException(403, "Admin only")
    return user


CurrentUser = Annotated[User, Depends(current_user)]
OptionalUser = Annotated[User | None, Depends(current_user_optional)]
AdminUser = Annotated[User, Depends(require_admin)]


async def audit(
    db: AsyncSession, request: Request, actor: User | None, action: str, target: str, **details: Any
) -> None:
    db.add(
        AuditLog(
            actor_id=actor.id if actor else None,
            action=action,
            target=target[:128],
            details=details,
            ip=client_ip(request),
        )
    )
