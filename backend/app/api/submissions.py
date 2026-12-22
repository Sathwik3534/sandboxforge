from __future__ import annotations

import asyncio
import hashlib
import json
import uuid
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request, Response
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import selectinload
from sse_starlette.sse import EventSourceResponse

from app.api.deps import DB, CurrentUser, RedisDep
from app.core.config import get_settings
from app.core.metrics import REJECTED, SUBMISSIONS_CREATED
from app.models import Problem, Submission, User
from app.schemas import JobOut, PlaygroundIn, SubmissionIn, SubmissionListItem, SubmissionOut
from app.services import events as ev
from app.services import queue as q
from app.services.languages import is_supported
from app.services.ratelimit import client_ip, enforce

router = APIRouter(tags=["submissions"])

SSE_MAX_LIFETIME_S = 300
SSE_MAX_PER_USER = 10
PLAYGROUND_TTL_S = 3600


# --------------------------------------------------------------------------- helpers
def to_out(s: Submission, viewer: User) -> SubmissionOut:
    owner_or_admin = viewer.id == s.user_id or viewer.is_admin
    return SubmissionOut(
        id=s.id,
        problem_slug=s.problem.slug,
        problem_title=s.problem.title,
        username=s.user.username,
        kind=s.kind,
        language=s.language,
        status=s.status,
        verdict=s.verdict,
        passed=s.passed,
        total=s.total,
        time_ms=s.time_ms,
        memory_kb=s.memory_kb,
        compile_output=s.compile_output,
        results=s.results or [],
        created_at=s.created_at,
        finished_at=s.finished_at,
        source=s.source if owner_or_admin else None,
    )


async def _abuse_checks(
    r: Redis, request: Request, user: User, kind: str, job_id: str, source: str, stdin: str = ""
) -> None:
    """Raises if the request must be refused; otherwise the job holds one of the user's slots."""
    s = get_settings()
    if len(source.encode("utf-8")) > s.max_source_bytes:
        REJECTED.labels("source_too_large").inc()
        raise HTTPException(413, f"Source exceeds {s.max_source_bytes // 1024} KB")
    if len(stdin.encode("utf-8")) > s.max_stdin_bytes:
        REJECTED.labels("stdin_too_large").inc()
        raise HTTPException(413, f"stdin exceeds {s.max_stdin_bytes // 1024} KB")
    limit = s.submit_rate_per_min if kind == "submit" else s.run_rate_per_min
    try:
        await enforce(r, f"ip:{client_ip(request)}", s.ip_rate_per_min, what="requests from this IP")
        await enforce(r, f"{kind}:user:{user.id}", limit, what=f"{kind} requests")
    except HTTPException:
        REJECTED.labels("rate_limited").inc()
        raise
    depth = await q.queue_depth(r)
    if sum(depth.values()) >= s.queue_max_depth:
        REJECTED.labels("backpressure").inc()
        raise HTTPException(503, "Judge is at capacity, please retry shortly", headers={"Retry-After": "10"})
    if not await q.reserve(r, str(user.id), job_id, s.max_concurrent_per_user):
        REJECTED.labels("concurrency").inc()
        raise HTTPException(
            429, "You already have the maximum number of jobs running", headers={"Retry-After": "3"}
        )


async def _load(db: DB, sid: uuid.UUID) -> Submission | None:
    return await db.scalar(
        select(Submission)
        .options(selectinload(Submission.problem), selectinload(Submission.user))
        .where(Submission.id == sid)
    )


async def _owned(db: DB, sid: uuid.UUID, user: User) -> Submission:
    s = await _load(db, sid)
    # 404 (not 403) for other people's submissions: don't confirm existence (IDOR)
    if s is None or (s.user_id != user.id and not user.is_admin):
        raise HTTPException(404, "Submission not found")
    return s


# --------------------------------------------------------------------------- submissions
@router.post("/submissions", response_model=SubmissionOut, status_code=202)
async def create_submission(
    body: SubmissionIn, request: Request, response: Response, db: DB, r: RedisDep, user: CurrentUser
) -> SubmissionOut:
    s = get_settings()
    if not is_supported(body.language):
        raise HTTPException(422, "Unsupported language")

    if body.idempotency_key:
        existing = await db.scalar(
            select(Submission.id).where(
                Submission.user_id == user.id, Submission.idempotency_key == body.idempotency_key
            )
        )
        if existing:
            response.status_code = 200
            return to_out(await _owned(db, existing, user), user)

    problem = await db.scalar(
        select(Problem).options(selectinload(Problem.tests)).where(Problem.slug == body.problem_slug)
    )
    if problem is None or (not problem.is_published and not user.is_admin):
        raise HTTPException(404, "Problem not found")

    sid = uuid.uuid4()
    await _abuse_checks(r, request, user, body.kind, str(sid), body.source)

    digest = hashlib.sha256(f"{problem.id}\0{body.language}\0{body.kind}\0{body.source}".encode()).hexdigest()
    dup_key = f"sf:dup:{user.id}:{digest}"
    if not await r.set(dup_key, str(sid), nx=True, ex=s.duplicate_window_s):
        await q.mark_inactive(r, str(user.id), str(sid))
        REJECTED.labels("duplicate").inc()
        raise HTTPException(
            409, {"message": "Identical code was just submitted", "submission_id": await r.get(dup_key)}
        )

    tests = [t for t in problem.tests if t.is_sample] if body.kind == "run" else problem.tests
    sub = Submission(
        id=sid,
        user_id=user.id,
        problem_id=problem.id,
        kind=body.kind,
        language=body.language,
        source=body.source,
        source_sha256=digest,
        idempotency_key=body.idempotency_key,
        total=len(tests),
    )
    db.add(sub)
    user_id = user.id
    try:
        await db.commit()
    except DBAPIError as exc:
        await db.rollback()
        await q.mark_inactive(r, str(user_id), str(sid))
        await r.delete(dup_key)
        if isinstance(exc, IntegrityError):  # same idempotency key, sent in parallel
            raise HTTPException(409, "This submission is already being processed") from exc
        raise
    await q.enqueue(r, q.Job(job_id=str(sub.id), kind="submission", user_id=str(user.id)))
    await ev.publish(r, str(sub.id), {"type": "queued", "seq": 0})
    SUBMISSIONS_CREATED.labels(body.kind, body.language).inc()
    return to_out(await _owned(db, sub.id, user), user)


@router.get("/submissions", response_model=list[SubmissionListItem])
async def list_submissions(
    db: DB,
    user: CurrentUser,
    problem: str | None = Query(default=None, max_length=80),
    kind: str = Query(default="submit", pattern="^(submit|run|all)$"),
    all_users: bool = Query(default=False, alias="all"),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[SubmissionListItem]:
    stmt = select(Submission).options(selectinload(Submission.problem)).order_by(Submission.created_at.desc())
    if not (all_users and user.is_admin):
        stmt = stmt.where(Submission.user_id == user.id)
    if kind != "all":
        stmt = stmt.where(Submission.kind == kind)
    if problem:
        stmt = stmt.join(Problem).where(Problem.slug == problem)
    rows = (await db.scalars(stmt.limit(limit))).all()
    return [
        SubmissionListItem(
            id=x.id,
            problem_slug=x.problem.slug,
            problem_title=x.problem.title,
            kind=x.kind,
            language=x.language,
            status=x.status,
            verdict=x.verdict,
            time_ms=x.time_ms,
            memory_kb=x.memory_kb,
            created_at=x.created_at,
        )
        for x in rows
    ]


@router.get("/submissions/{sid}", response_model=SubmissionOut)
async def get_submission(sid: uuid.UUID, db: DB, user: CurrentUser) -> SubmissionOut:
    return to_out(await _owned(db, sid, user), user)


@router.get("/submissions/{sid}/runtime-distribution")
async def runtime_distribution(sid: uuid.UUID, db: DB, user: CurrentUser) -> dict[str, Any]:
    """Accepted runtimes for the same problem+language, for the sparkline."""
    s = await _owned(db, sid, user)
    times = (
        await db.scalars(
            select(Submission.time_ms)
            .where(
                Submission.problem_id == s.problem_id,
                Submission.language == s.language,
                Submission.verdict == "AC",
                Submission.kind == "submit",
                Submission.time_ms.is_not(None),
            )
            .order_by(Submission.created_at.desc())
            .limit(500)
        )
    ).all()
    vals = sorted(float(t) for t in times if t is not None)
    beats = None
    if s.time_ms is not None and vals:
        beats = round(100 * sum(1 for t in vals if t > s.time_ms) / len(vals), 1)
    return {"times": vals, "mine": s.time_ms, "beats": beats}


@router.get("/submissions/{sid}/events")
async def submission_events(
    sid: uuid.UUID, request: Request, db: DB, r: RedisDep, user: CurrentUser
) -> EventSourceResponse:
    await enforce(r, f"sse:{user.id}", get_settings().sse_rate_per_min, what="live-update connections")
    sub = await _owned(db, sid, user)
    final = None
    if sub.status in ("done", "failed"):
        final = {"type": "snapshot", "submission": json.loads(to_out(sub, user).model_dump_json())}
    return EventSourceResponse(_stream(r, request, str(user.id), str(sid), final), ping=15)


async def _stream(
    r: Redis, request: Request, user_id: str, job_id: str, final: dict[str, Any] | None
) -> AsyncIterator[dict[str, str]]:
    if final is not None:
        yield {"event": "message", "data": json.dumps(final)}
        return
    # Every stream holds a Redis connection, so cap them per user; the client retries with backoff.
    owner, slot = f"sse:{user_id}", uuid.uuid4().hex
    if not await q.reserve(r, owner, slot, SSE_MAX_PER_USER):
        return
    pubsub = r.pubsub()
    await pubsub.subscribe(ev.channel(job_id))  # subscribe BEFORE replaying history: no gap
    try:
        last_seq = -1
        for raw in await ev.history(r, job_id):
            data = json.loads(raw)
            last_seq = max(last_seq, int(data.get("seq", -1)))
            yield {"event": "message", "data": raw}
            if data.get("type") in ("done", "error"):
                return
        loop = asyncio.get_running_loop()
        deadline = loop.time() + SSE_MAX_LIFETIME_S
        while loop.time() < deadline:
            if await request.is_disconnected():
                return
            msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if not msg:
                continue
            raw = msg["data"]
            data = json.loads(raw)
            if int(data.get("seq", -1)) <= last_seq:
                continue
            last_seq = int(data.get("seq", -1))
            yield {"event": "message", "data": raw}
            if data.get("type") in ("done", "error"):
                return
    finally:
        await q.mark_inactive(r, owner, slot)
        await pubsub.unsubscribe()
        await pubsub.aclose()


# --------------------------------------------------------------------------- playground
@router.post("/playground", response_model=JobOut, status_code=202)
async def create_playground(body: PlaygroundIn, request: Request, r: RedisDep, user: CurrentUser) -> JobOut:
    if not is_supported(body.language):
        raise HTTPException(422, "Unsupported language")
    job_id = str(uuid.uuid4())
    await _abuse_checks(r, request, user, "run", job_id, body.source, body.stdin)
    key = f"sf:pg:{job_id}"
    await r.hset(
        key,
        mapping={
            "user_id": str(user.id),
            "language": body.language,
            "source": body.source,
            "stdin": body.stdin,
            "status": "queued",
        },
    )
    await r.expire(key, PLAYGROUND_TTL_S)
    await q.enqueue(r, q.Job(job_id=job_id, kind="playground", user_id=str(user.id)))
    await ev.publish(r, job_id, {"type": "queued", "seq": 0})
    SUBMISSIONS_CREATED.labels("playground", body.language).inc()
    return JobOut(id=job_id, status="queued")


async def _pg_owned(r: Redis, job_id: uuid.UUID, user: User) -> dict[str, str]:
    data: dict[str, str] = await r.hgetall(f"sf:pg:{job_id}")
    if not data or (data.get("user_id") != str(user.id) and not user.is_admin):
        raise HTTPException(404, "Run not found")
    return data


@router.get("/playground/{job_id}")
async def get_playground(job_id: uuid.UUID, r: RedisDep, user: CurrentUser) -> dict[str, Any]:
    data = await _pg_owned(r, job_id, user)
    result = json.loads(data["result"]) if data.get("result") else None
    return {"id": str(job_id), "status": data.get("status"), "result": result}


@router.get("/playground/{job_id}/events")
async def playground_events(
    job_id: uuid.UUID, request: Request, r: RedisDep, user: CurrentUser
) -> EventSourceResponse:
    await enforce(r, f"sse:{user.id}", get_settings().sse_rate_per_min, what="live-update connections")
    await _pg_owned(r, job_id, user)
    return EventSourceResponse(_stream(r, request, str(user.id), str(job_id), None), ping=15)
