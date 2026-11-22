"""Leaderboard: solved count desc, then penalty asc. Cached in a Redis ZSET.

penalty = 20 x (wrong attempts before the first AC) summed over solved problems
(CE and IE never count, like ICPC).
"""

from __future__ import annotations

import uuid
from collections import defaultdict

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Submission, User

ZKEY = "sf:lb"
PENALTY_PER_WRONG = 20
NON_PENALIZED = {"CE", "IE"}


def score(solved: int, penalty: int) -> float:
    return solved * 1_000_000 - min(penalty, 999_999)


async def compute_user(db: AsyncSession, user_id: uuid.UUID) -> tuple[int, int]:
    rows = (
        await db.execute(
            select(Submission.problem_id, Submission.verdict)
            .where(Submission.user_id == user_id, Submission.kind == "submit", Submission.status == "done")
            .order_by(Submission.created_at)
        )
    ).all()
    wrong: dict[int, int] = defaultdict(int)
    solved: set[int] = set()
    penalty = 0
    for pid, verdict in rows:
        if pid in solved:
            continue
        if verdict == "AC":
            solved.add(pid)
            penalty += wrong[pid] * PENALTY_PER_WRONG
        elif verdict not in NON_PENALIZED:
            wrong[pid] += 1
    return len(solved), penalty


async def refresh_user(db: AsyncSession, r: Redis, user: User) -> None:
    solved, penalty = await compute_user(db, user.id)
    member = str(user.id)
    pipe = r.pipeline()
    if solved:
        pipe.zadd(ZKEY, {member: score(solved, penalty)})
    else:
        pipe.zrem(ZKEY, member)
    pipe.hset(f"sf:lb:u:{member}", mapping={"username": user.username, "solved": solved, "penalty": penalty})
    await pipe.execute()


async def rebuild(db: AsyncSession, r: Redis) -> int:
    await r.delete(ZKEY)
    users = (await db.scalars(select(User))).all()
    for u in users:
        await refresh_user(db, r, u)
    return len(users)


async def top(r: Redis, limit: int = 100, offset: int = 0) -> list[dict[str, int | str]]:
    ids = await r.zrevrange(ZKEY, offset, offset + limit - 1)
    out: list[dict[str, int | str]] = []
    if not ids:
        return out
    pipe = r.pipeline()
    for uid in ids:
        pipe.hgetall(f"sf:lb:u:{uid}")
    infos = await pipe.execute()
    for i, info in enumerate(infos):
        if not info:
            continue
        out.append(
            {
                "rank": offset + i + 1,
                "username": info["username"],
                "solved": int(info["solved"]),
                "penalty": int(info["penalty"]),
            }
        )
    return out


async def rank_of(r: Redis, user_id: uuid.UUID) -> int | None:
    rk = await r.zrevrank(ZKEY, str(user_id))
    return None if rk is None else int(rk) + 1
