from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import DB, AdminUser, RedisDep, audit
from app.models import AuditLog, Problem, Submission, TestCaseModel
from app.schemas import AdminProblemOut, ProblemIn, TestCaseIn
from app.services import events as ev
from app.services import leaderboard as lb
from app.services import queue as q
from app.services.languages import is_supported

router = APIRouter(prefix="/admin", tags=["admin"])


def _out(p: Problem) -> AdminProblemOut:
    return AdminProblemOut(
        id=p.id,
        slug=p.slug,
        title=p.title,
        statement_md=p.statement_md,
        difficulty=p.difficulty,  # type: ignore[arg-type]
        tags=p.tags or [],
        time_limit_ms=p.time_limit_ms,
        memory_limit_mb=p.memory_limit_mb,
        checker=p.checker,
        checker_source=p.checker_source,
        float_tolerance=p.float_tolerance,  # type: ignore[arg-type]
        starter_code=p.starter_code or {},
        is_published=p.is_published,
        tests=[
            TestCaseIn(input=t.input, expected=t.expected, is_sample=t.is_sample, explanation=t.explanation)
            for t in p.tests
        ],
    )


def _validate(body: ProblemIn) -> None:
    if body.checker == "custom" and not body.checker_source:
        raise HTTPException(422, "custom checker requires checker_source")
    for lang in body.starter_code:
        if not is_supported(lang):
            raise HTTPException(422, f"unknown language in starter_code: {lang}")


def _apply(p: Problem, body: ProblemIn) -> None:
    for field in (
        "slug",
        "title",
        "statement_md",
        "difficulty",
        "tags",
        "time_limit_ms",
        "memory_limit_mb",
        "checker",
        "checker_source",
        "float_tolerance",
        "starter_code",
        "is_published",
    ):
        setattr(p, field, getattr(body, field))
    p.tests = [
        TestCaseModel(
            ordinal=i, input=t.input, expected=t.expected, is_sample=t.is_sample, explanation=t.explanation
        )
        for i, t in enumerate(body.tests)
    ]


async def _get(db: DB, pid: int) -> Problem:
    p = await db.scalar(select(Problem).options(selectinload(Problem.tests)).where(Problem.id == pid))
    if p is None:
        raise HTTPException(404, "Problem not found")
    return p


@router.get("/problems")
async def admin_list(db: DB, _: AdminUser) -> list[dict[str, Any]]:
    rows = (await db.scalars(select(Problem).options(selectinload(Problem.tests)).order_by(Problem.id))).all()
    return [
        {
            "id": p.id,
            "slug": p.slug,
            "title": p.title,
            "difficulty": p.difficulty,
            "is_published": p.is_published,
            "tests": len(p.tests),
            "samples": sum(t.is_sample for t in p.tests),
        }
        for p in rows
    ]


@router.get("/problems/{pid}", response_model=AdminProblemOut)
async def admin_get(pid: int, db: DB, _: AdminUser) -> AdminProblemOut:
    return _out(await _get(db, pid))


@router.post("/problems", response_model=AdminProblemOut, status_code=201)
async def admin_create(body: ProblemIn, request: Request, db: DB, admin: AdminUser) -> AdminProblemOut:
    _validate(body)
    if await db.scalar(select(Problem.id).where(Problem.slug == body.slug)):
        raise HTTPException(409, "Slug already exists")
    p = Problem()
    _apply(p, body)
    db.add(p)
    await db.flush()
    await audit(db, request, admin, "problem.create", f"problem:{p.id}", slug=p.slug, tests=len(body.tests))
    await db.commit()
    return _out(await _get(db, p.id))


@router.put("/problems/{pid}", response_model=AdminProblemOut)
async def admin_update(
    pid: int, body: ProblemIn, request: Request, db: DB, admin: AdminUser
) -> AdminProblemOut:
    _validate(body)
    p = await _get(db, pid)
    clash = await db.scalar(select(Problem.id).where(Problem.slug == body.slug, Problem.id != pid))
    if clash:
        raise HTTPException(409, "Slug already exists")
    _apply(p, body)
    await audit(db, request, admin, "problem.update", f"problem:{pid}", slug=body.slug, tests=len(body.tests))
    await db.commit()
    return _out(await _get(db, pid))


@router.delete("/problems/{pid}", status_code=204)
async def admin_delete(pid: int, request: Request, db: DB, admin: AdminUser) -> Response:
    p = await _get(db, pid)
    await audit(db, request, admin, "problem.delete", f"problem:{pid}", slug=p.slug)
    await db.delete(p)
    await db.commit()
    return Response(status_code=204)


@router.post("/submissions/{sid}/rerun", status_code=202)
async def admin_rerun(
    sid: uuid.UUID, request: Request, db: DB, r: RedisDep, admin: AdminUser
) -> dict[str, str]:
    s = await db.get(Submission, sid)
    if s is None:
        raise HTTPException(404, "Submission not found")
    s.status, s.verdict, s.passed, s.results, s.finished_at = "queued", None, 0, [], None
    await audit(db, request, admin, "submission.rerun", f"submission:{sid}")
    await db.commit()
    await r.delete(ev.history_key(str(sid)))
    await q.enqueue(
        r, q.Job(job_id=str(sid), kind="submission", user_id=str(s.user_id)), dedupe=uuid.uuid4().hex
    )
    return {"status": "queued"}


@router.get("/audit")
async def admin_audit(db: DB, _: AdminUser, limit: int = Query(default=100, le=500)) -> list[dict[str, Any]]:
    rows = (await db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit))).all()
    return [
        {
            "id": a.id,
            "actor_id": str(a.actor_id) if a.actor_id else None,
            "action": a.action,
            "target": a.target,
            "details": a.details,
            "ip": a.ip,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]


@router.get("/queue")
async def admin_queue(r: RedisDep, _: AdminUser) -> dict[str, Any]:
    dead = await r.xrevrange(q.DEAD, count=20)
    return {"depth": await q.queue_depth(r), "dead_letters": [{"id": i, **f} for i, f in dead]}


@router.post("/leaderboard/rebuild")
async def admin_rebuild(request: Request, db: DB, r: RedisDep, admin: AdminUser) -> dict[str, int]:
    n = await lb.rebuild(db, r)
    await audit(db, request, admin, "leaderboard.rebuild", "leaderboard")
    await db.commit()
    return {"users": n}
