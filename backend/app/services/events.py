"""Live progress events: workers PUBLISH, the API relays them over SSE.

Each event is also appended to a short capped list so a client that connects
late (or reconnects) can replay the timeline before following live updates.
"""

from __future__ import annotations

import json
from typing import Any

from redis.asyncio import Redis

EVENT_TTL_S = 3600
MAX_EVENTS = 300


def channel(job_id: str) -> str:
    return f"sf:events:{job_id}"


def history_key(job_id: str) -> str:
    return f"sf:events:{job_id}:log"


async def publish(r: Redis, job_id: str, event: dict[str, Any]) -> None:
    payload = json.dumps(event, separators=(",", ":"))
    pipe = r.pipeline()
    pipe.rpush(history_key(job_id), payload)
    pipe.ltrim(history_key(job_id), -MAX_EVENTS, -1)
    pipe.expire(history_key(job_id), EVENT_TTL_S)
    pipe.publish(channel(job_id), payload)
    await pipe.execute()


async def history(r: Redis, job_id: str) -> list[str]:
    return list(await r.lrange(history_key(job_id), 0, -1))
