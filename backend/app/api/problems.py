from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import case, func, select
from sqlalchemy.orm import selectinload

from app.api.deps import DB, OptionalUser
from app.models import Problem, Submission
from app.schemas import LanguageOut, ProblemDetail, ProblemSummary, SampleOut
from app.services.languages import languages

router = APIRouter(tags=["problems"])


@router.get("/languages", response_model=list[LanguageOut])
async def list_languages() -> list[LanguageOut]:
    return [
        LanguageOut(
            key=k, display_name=v["display_name"], monaco=v.get("monaco", k), template=v.get("template", "")
        )
        for k, v in languages().items()
    ]


async def _user_status(db: DB, user_id: object) -> tuple[set[int], set[int]]:
    rows = (
        await db.execute(
            select(Submission.problem_id, func.max(case((Submission.verdict == "AC", 1), else_=0)))
            .where(Submission.user_id == user_id, Submission.kind == "submit")
            .group_by(Submission.problem_id)
        )
    ).all()
    attempted = {pid for pid, _ in rows}
    solved = {pid for pid, ac in rows if ac}
    return solved, attempted


async def _acceptance(db: DB) -> dict[int, float]:
    rows = (
        await db.execute(
            select(Submission.problem_id, func.count().filter(Submission.verdict == "AC"), func.count())
            .where(Submission.kind == "submit", Submission.status == "done")
            .group_by(Submission.problem_id)
        )
    ).all()
    return {pid: round(100 * ac / total, 1) for pid, ac, total in rows if total}


@router.get("/problems", response_model=list[ProblemSummary])
async def list_problems(
    db: DB,
    user: OptionalUser,
    q: str | None = Query(default=None, max_length=80),
    difficulty: str | None = Query(default=None, pattern="^(easy|medium|hard)$"),
    tag: str | None = Query(default=None, max_length=32),
) -> list[ProblemSummary]:
    stmt = select(Problem).where(Problem.is_published.is_(True)).order_by(Problem.id)
    if difficulty:
        stmt = stmt.where(Problem.difficulty == difficulty)
    if q:
        stmt = stmt.where(Problem.title.ilike(f"%{q.replace('%', '').replace('_', '')}%"))
    problems = (await db.scalars(stmt)).all()
    if tag:
        problems = [p for p in problems if tag.lower() in (p.tags or [])]
    solved, attempted = await _user_status(db, user.id) if user else (set(), set())
    acc = await _acceptance(db)
    return [
        ProblemSummary(
            slug=p.slug,
            title=p.title,
            difficulty=p.difficulty,
            tags=p.tags or [],  # type: ignore[arg-type]
            solved=p.id in solved,
            attempted=p.id in attempted,
            acceptance=acc.get(p.id),
        )
        for p in problems
    ]


@router.get("/problems/{slug}", response_model=ProblemDetail)
async def get_problem(slug: str, db: DB, user: OptionalUser) -> ProblemDetail:
    p = await db.scalar(select(Problem).options(selectinload(Problem.tests)).where(Problem.slug == slug))
    if p is None or (not p.is_published and not (user and user.is_admin)):
        raise HTTPException(404, "Problem not found")
    solved, attempted = await _user_status(db, user.id) if user else (set(), set())
    # Only sample tests ever leave the API. Hidden tests are never serialized here.
    samples = [
        SampleOut(input=t.input, expected=t.expected, explanation=t.explanation)
        for t in p.tests
        if t.is_sample
    ]
    starters = {k: v.get("template", "") for k, v in languages().items()}
    starters.update(p.starter_code or {})
    return ProblemDetail(
        id=p.id,
        slug=p.slug,
        title=p.title,
        difficulty=p.difficulty,
        tags=p.tags or [],  # type: ignore[arg-type]
        statement_md=p.statement_md,
        time_limit_ms=p.time_limit_ms,
        memory_limit_mb=p.memory_limit_mb,
        checker=p.checker,
        samples=samples,
        starter_code=starters,  # type: ignore[arg-type]
        solved=p.id in solved,
        attempted=p.id in attempted,
        acceptance=(await _acceptance(db)).get(p.id),
    )
