"""Redis Streams job queue shared by the API (producer) and workers (consumers).

Layout
------
sf:q:playground / sf:q:submit   streams (lanes), consumer group "workers"
sf:q:delayed                    ZSET of retry payloads scored by due time
sf:q:dead                       dead-letter stream
sf:job:{id}:enq                 idempotency key for enqueue (SET NX)
sf:job:{id}:lock                processing lock (SET NX EX)
sf:active:{user}                SET of the user's in-flight job ids
"""

from __future__ import annotations

import json
import random
import time
from dataclasses import asdict, dataclass
from typing import Any, Literal

from redis.asyncio import Redis

Lane = Literal["playground", "submit"]
LANES: tuple[Lane, ...] = ("playground", "submit")
GROUP = "workers"
DELAYED = "sf:q:delayed"
DEAD = "sf:q:dead"
STREAM_MAXLEN = 100_000


def stream_key(lane: Lane) -> str:
    return f"sf:q:{lane}"


@dataclass(frozen=True, slots=True)
class Job:
    job_id: str
    kind: Literal["submission", "playground"]
    user_id: str
    attempt: int = 0

    @property
    def lane(self) -> Lane:
        return "playground" if self.kind == "playground" else "submit"

    def to_fields(self) -> dict[str, str]:
        return {k: str(v) for k, v in asdict(self).items()}

    @classmethod
    def from_fields(cls, f: dict[str, Any]) -> Job:
        kind = f.get("kind")
        if kind not in ("submission", "playground"):
            raise ValueError("bad job kind")
        job_id = str(f["job_id"])
        if not (8 <= len(job_id) <= 64) or not all(c.isalnum() or c == "-" for c in job_id):
            raise ValueError("bad job id")
        return cls(
            job_id=job_id,
            kind=kind,
            user_id=str(f.get("user_id", ""))[:64],
            attempt=max(0, min(100, int(f.get("attempt", 0)))),
        )


async def ensure_groups(r: Redis) -> None:
    for lane in LANES:
        try:
            await r.xgroup_create(stream_key(lane), GROUP, id="0", mkstream=True)
        except Exception as exc:  # BUSYGROUP = already exists
            if "BUSYGROUP" not in str(exc):
                raise


async def enqueue(r: Redis, job: Job, *, dedupe: str | None = None, idempotency_ttl_s: int = 3600) -> bool:
    """Enqueue once per (job_id, attempt) unless an explicit dedupe token is given
    (admin reruns). Returns False if it was a duplicate."""
    token = dedupe or str(job.attempt)
    if not await r.set(f"sf:job:{job.job_id}:enq:{token}", "1", nx=True, ex=idempotency_ttl_s):
        return False
    await r.xadd(stream_key(job.lane), job.to_fields(), maxlen=STREAM_MAXLEN, approximate=True)
    return True


async def queue_depth(r: Redis) -> dict[str, int]:
    """Backlog per lane = undelivered entries + delivered-but-unacked."""
    out: dict[str, int] = {}
    for lane in LANES:
        key = stream_key(lane)
        try:
            groups = await r.xinfo_groups(key)
        except Exception:
            out[lane] = 0
            continue
        lag = 0
        pending = 0
        for g in groups:
            if g.get("name") == GROUP:
                pending = int(g.get("pending") or 0)
                lag_v = g.get("lag")
                lag = int(lag_v) if lag_v is not None else int(await r.xlen(key))
        out[lane] = lag + pending
    out["delayed"] = int(await r.zcard(DELAYED))
    return out


def backoff_s(attempt: int, base: float = 2.0, cap: float = 60.0) -> float:
    """Exponential backoff with full jitter."""
    return random.uniform(0, min(cap, base * (2**attempt)))  # noqa: S311 - not crypto


async def schedule_retry(r: Redis, job: Job) -> None:
    nxt = Job(job.job_id, job.kind, job.user_id, job.attempt + 1)
    await r.zadd(DELAYED, {json.dumps(nxt.to_fields()): time.time() + backoff_s(job.attempt)})


_PROMOTE_LUA = """
local due = redis.call('ZRANGEBYSCORE', KEYS[1], '-inf', ARGV[1], 'LIMIT', 0, 50)
for _, m in ipairs(due) do redis.call('ZREM', KEYS[1], m) end
return due
"""


async def promote_due(r: Redis) -> int:
    """Move due retries back onto their lane. Atomic, so N workers can all call it."""
    due = await r.eval(_PROMOTE_LUA, 1, DELAYED, str(time.time()))  # type: ignore[misc]
    n = 0
    for raw in due or []:
        try:
            job = Job.from_fields(json.loads(raw))
        except (ValueError, KeyError, json.JSONDecodeError):
            continue
        if await enqueue(r, job):
            n += 1
    return n


async def dead_letter(r: Redis, job: Job, reason: str) -> None:
    await r.xadd(
        DEAD,
        {**job.to_fields(), "reason": reason[:500], "ts": str(int(time.time()))},
        maxlen=10_000,
        approximate=True,
    )


# ---- per-user in-flight tracking (max concurrent submissions) -------------
async def active_count(r: Redis, user_id: str) -> int:
    return int(await r.scard(f"sf:active:{user_id}"))


_RESERVE_LUA = """
if redis.call('SCARD', KEYS[1]) >= tonumber(ARGV[2]) then return 0 end
redis.call('SADD', KEYS[1], ARGV[1])
redis.call('EXPIRE', KEYS[1], 600)
return 1
"""


async def reserve(r: Redis, owner: str, item: str, limit: int) -> bool:
    """Atomically take one of the owner's slots; free it with mark_inactive()."""
    return bool(await r.eval(_RESERVE_LUA, 1, f"sf:active:{owner}", item, str(limit)))  # type: ignore[misc]


async def mark_active(r: Redis, user_id: str, job_id: str) -> None:
    key = f"sf:active:{user_id}"
    await r.sadd(key, job_id)
    await r.expire(key, 600)  # self-heals if a worker dies mid-job


async def mark_inactive(r: Redis, user_id: str, job_id: str) -> None:
    await r.srem(f"sf:active:{user_id}", job_id)
