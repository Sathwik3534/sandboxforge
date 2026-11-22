from __future__ import annotations

from redis.asyncio import Redis

from app.core.config import get_settings

_redis: Redis | None = None


def get_redis() -> Redis:
    global _redis
    if _redis is None:
        _redis = Redis.from_url(get_settings().redis_url, decode_responses=True, health_check_interval=30)
    return _redis


def set_redis(r: Redis | None) -> None:
    """Test hook (fakeredis)."""
    global _redis
    _redis = r
