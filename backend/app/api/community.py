"""Leaderboard and public profiles."""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.api.deps import DB, RedisDep
from app.models import Problem, Submission, User
from app.schemas import HeatmapDay, LeaderboardRow, ProfileOut, SubmissionListItem
from app.services import leaderboard as lb

router = APIRouter(tags=["community"])


@router.get("/leaderboard", response_model=list[LeaderboardRow])
async def leaderboard(
    r: RedisDep,
    db: DB,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=1_000_000),
) -> list[LeaderboardRow]:
    rows = await lb.top(r, limit, offset)
    if not rows and offset == 0 and not await r.exists(lb.ZKEY):
        await lb.rebuild(db, r)  # cold cache (e.g. Redis restarted)
        rows = await lb.top(r, limit, offset)
    return [LeaderboardRow(**row) for row in rows]  # type: ignore[arg-type]


@router.get("/users/{username}", response_model=ProfileOut)
async def profile(username: str, db: DB, r: RedisDep) -> ProfileOut:
    user = await db.scalar(select(User).where(User.username == username))
    if user is None:
        raise HTTPException(404, "User not found")
    since = datetime.now(UTC) - timedelta(days=365)
    subs = (
        await db.scalars(
            select(Submission)
            .options(selectinload(Submission.problem))
            .where(Submission.user_id == user.id, Submission.kind == "submit")
            .order_by(Submission.created_at.desc())
        )
    ).all()
    solved_ids = {s.problem_id for s in subs if s.verdict == "AC"}
    by_diff: Counter[str] = Counter()
    if solved_ids:
        for (diff,) in (await db.execute(select(Problem.difficulty).where(Problem.id.in_(solved_ids)))).all():
            by_diff[diff] += 1
    day_counts: Counter[str] = Counter()
    for s in subs:
        created = s.created_at if s.created_at.tzinfo else s.created_at.replace(tzinfo=UTC)
        if created >= since:
            day_counts[created.date().isoformat()] += 1
    done = [s for s in subs if s.status == "done"]
    ac = sum(1 for s in done if s.verdict == "AC")
    _ = func  # keep import for typing tools
    return ProfileOut(
        username=user.username,
        joined=user.created_at,
        solved=len(solved_ids),
        submissions=len(subs),
        acceptance=round(100 * ac / len(done), 1) if done else 0.0,
        rank=await lb.rank_of(r, user.id),
        by_difficulty={k: by_diff.get(k, 0) for k in ("easy", "medium", "hard")},
        languages=dict(Counter(s.language for s in subs)),
        heatmap=[HeatmapDay(date=d, count=c) for d, c in sorted(day_counts.items())],
        recent=[
            SubmissionListItem(
                id=s.id,
                problem_slug=s.problem.slug,
                problem_title=s.problem.title,
                kind=s.kind,
                language=s.language,
                status=s.status,
                verdict=s.verdict,
                time_ms=s.time_ms,
                memory_kb=s.memory_kb,
                created_at=s.created_at,
            )
            for s in subs[:15]
        ],
    )
