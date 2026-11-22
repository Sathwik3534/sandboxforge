"""Sliding-window rate limiter on Redis sorted sets (exact, atomic via Lua)."""

from __future__ import annotations

import time
import uuid

from fastapi import HTTPException, Request
from redis.asyncio import Redis

_LUA = """
local key, now, window, limit = KEYS[1], tonumber(ARGV[1]), tonumber(ARGV[2]), tonumber(ARGV[3])
redis.call('ZREMRANGEBYSCORE', key, 0, now - window)
local n = redis.call('ZCARD', key)
if n >= limit then
  local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
  return {0, math.ceil((tonumber(oldest[2]) + window - now))}
end
redis.call('ZADD', key, now, ARGV[4])
redis.call('PEXPIRE', key, window)
return {1, 0}
"""


async def hit(r: Redis, key: str, limit: int, window_s: int = 60) -> tuple[bool, int]:
    now_ms = int(time.time() * 1000)
    allowed, retry_ms = await r.eval(  # type: ignore[misc]
        _LUA, 1, f"sf:rl:{key}", str(now_ms), str(window_s * 1000), str(limit), uuid.uuid4().hex
    )
    return bool(allowed), max(1, int(retry_ms) // 1000)


async def enforce(r: Redis, key: str, limit: int, window_s: int = 60, what: str = "requests") -> None:
    ok, retry = await hit(r, key, limit, window_s)
    if not ok:
        raise HTTPException(
            status_code=429,
            detail=f"Too many {what}. Try again in {retry}s.",
            headers={"Retry-After": str(retry)},
        )


def client_ip(request: Request) -> str:
    # uvicorn --proxy-headers already resolved X-Forwarded-For from trusted proxies
    return request.client.host if request.client else "unknown"
