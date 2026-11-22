"""Turns a queue job into a verdict. Runs the (blocking) judge in a thread and
bridges its progress callbacks back onto the event loop for publishing."""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any

import structlog
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.db import sessionmaker
from app.core.metrics import RUN_LATENCY, VERDICT_LATENCY, VERDICTS
from app.models import Problem, Submission, User
from app.services import events as ev
from app.services import leaderboard as lb
from app.services.queue import Job
from sfsandbox import CheckerSpec, Judge, TestCase, Verdict
from sfsandbox.checker import CheckerKind

log = structlog.get_logger("worker.processor")

MAX_TEST_BYTES = 16 * 1024 * 1024  # never trust stored test data to be sane
MAX_TESTS = 200


class Emitter:
    """Thread-safe event publisher with a monotonically increasing seq."""

    def __init__(self, r: Redis, job_id: str, loop: asyncio.AbstractEventLoop) -> None:
        self.r, self.job_id, self.loop = r, job_id, loop
        self.seq = 0
        self.futures: list[Any] = []

    def __call__(self, event: dict[str, Any]) -> None:  # called from the judge thread
        self.seq += 1
        payload = {**event, "seq": self.seq}
        self.futures.append(
            asyncio.run_coroutine_threadsafe(ev.publish(self.r, self.job_id, payload), self.loop)
        )

    async def emit(self, event: dict[str, Any]) -> None:  # called on the loop
        self.seq += 1
        await ev.publish(self.r, self.job_id, {**event, "seq": self.seq})

    async def flush(self) -> None:
        for f in self.futures:
            await asyncio.wrap_future(f)
        self.futures.clear()


def _tests_from(problem: Problem, kind: str) -> list[TestCase]:
    rows = [t for t in problem.tests if t.is_sample] if kind == "run" else list(problem.tests)
    if len(rows) > MAX_TESTS:
        raise ValueError(f"problem has too many tests ({len(rows)})")
    tests: list[TestCase] = []
    total = 0
    for t in rows:
        inp, exp = (t.input or "").encode("utf-8"), (t.expected or "").encode("utf-8")
        total += len(inp) + len(exp)
        if total > MAX_TEST_BYTES * 4:
            raise ValueError("test data too large")
        tests.append(TestCase(input=inp, expected=exp, hidden=not t.is_sample, id=t.id))
    return tests


def _checker(p: Problem) -> CheckerSpec:
    kind: CheckerKind = p.checker if p.checker in ("exact", "whitespace", "float", "custom") else "whitespace"  # type: ignore[assignment]
    return CheckerSpec(
        kind=kind,
        float_abs_tol=p.float_tolerance,
        float_rel_tol=p.float_tolerance,  # type: ignore[arg-type]
        custom_source=p.checker_source,
    )


async def process_submission(judge: Judge, r: Redis, job: Job) -> str:
    loop = asyncio.get_running_loop()
    sid = uuid.UUID(job.job_id)
    async with sessionmaker()() as db:
        sub = await db.scalar(
            select(Submission)
            .options(selectinload(Submission.problem).selectinload(Problem.tests))
            .where(Submission.id == sid)
        )
        if sub is None:
            log.warning("submission vanished", job_id=job.job_id)
            return "missing"
        if sub.status == "done":
            return "duplicate"  # idempotent: already judged by an earlier delivery
        problem = sub.problem
        tests = _tests_from(problem, sub.kind)
        sub.status, sub.attempts = "compiling", sub.attempts + 1
        await db.commit()
        language, source, kind, created = sub.language, sub.source, sub.kind, sub.created_at

    emitter = Emitter(r, job.job_id, loop)
    state = {"running": False}

    def on_event(e: dict[str, Any]) -> None:
        if e["type"] == "running" and not state["running"]:
            state["running"] = True
            asyncio.run_coroutine_threadsafe(_set_status(sid, "running"), loop)
        if e["type"] == "done":
            return  # we emit our own richer "done" after persisting
        emitter(e)

    started = time.perf_counter()
    report = await asyncio.to_thread(
        judge.judge,
        language=language,
        source=source,
        tests=tests,
        time_limit_s=problem.time_limit_ms / 1000,
        memory_mb=problem.memory_limit_mb,
        checker=_checker(problem),
        on_event=on_event,
        stop_on_failure=True,
    )
    await emitter.flush()
    RUN_LATENCY.labels("submit", language).observe(time.perf_counter() - started)

    async with sessionmaker()() as db:
        sub2 = await db.get(Submission, sid)
        assert sub2 is not None
        sub2.status = "done"
        sub2.verdict = report.verdict.value
        sub2.passed = report.passed
        sub2.total = report.total
        sub2.time_ms = report.time_ms if report.tests else None
        sub2.memory_kb = report.memory_kb if report.tests else None
        sub2.compile_output = report.compile_output[:16_000] or None
        sub2.results = [t.public() for t in report.tests]
        sub2.finished_at = datetime.now(UTC)
        await db.commit()
        if kind == "submit":
            user = await db.get(User, sub2.user_id)
            if user:
                await lb.refresh_user(db, r, user)

    VERDICTS.labels(report.verdict.value, language, kind).inc()
    created_aware = created if created.tzinfo else created.replace(tzinfo=UTC)
    VERDICT_LATENCY.labels("submit").observe((datetime.now(UTC) - created_aware).total_seconds())
    await emitter.emit(
        {
            "type": "done",
            "verdict": report.verdict.value,
            "passed": report.passed,
            "total": report.total,
            "time_ms": report.time_ms,
            "memory_kb": report.memory_kb,
            "compile_output": report.compile_output[:16_000],
        }
    )
    log.info(
        "judged",
        job_id=job.job_id,
        verdict=report.verdict.value,
        lang=language,
        kind=kind,
        passed=report.passed,
        total=report.total,
    )
    return report.verdict.value


async def _set_status(sid: uuid.UUID, status: str) -> None:
    async with sessionmaker()() as db:
        s = await db.get(Submission, sid)
        if s and s.status not in ("done", "failed"):
            s.status = status
            await db.commit()


async def process_playground(judge: Judge, r: Redis, job: Job) -> str:
    key = f"sf:pg:{job.job_id}"
    data: dict[str, str] = await r.hgetall(key)
    if not data:
        return "missing"
    if data.get("status") == "done":
        return "duplicate"
    await r.hset(key, "status", "running")
    loop = asyncio.get_running_loop()
    emitter = Emitter(r, job.job_id, loop)
    started = time.perf_counter()
    res = await asyncio.to_thread(
        judge.run_playground,
        language=data["language"],
        source=data["source"],
        stdin=data.get("stdin", "").encode("utf-8"),
        time_limit_s=2.0,
        memory_mb=256,
        on_event=emitter,
    )
    await emitter.flush()
    RUN_LATENCY.labels("playground", data["language"]).observe(time.perf_counter() - started)
    result = {**asdict(res), "verdict": res.verdict.value}
    await r.hset(key, mapping={"status": "done", "result": json.dumps(result)})
    VERDICTS.labels(res.verdict.value, data["language"], "playground").inc()
    await emitter.emit({"type": "done", "verdict": res.verdict.value, "result": result})
    return res.verdict.value


async def mark_failed(r: Redis, job: Job, reason: str) -> None:
    """Called when a job is dead-lettered: surface an Internal Error, never hang the UI."""
    if job.kind == "submission":
        async with sessionmaker()() as db:
            s = await db.get(Submission, uuid.UUID(job.job_id))
            if s and s.status != "done":
                s.status, s.verdict, s.finished_at = "failed", Verdict.INTERNAL_ERROR.value, datetime.now(UTC)
                await db.commit()
    else:
        await r.hset(f"sf:pg:{job.job_id}", "status", "failed")
    await ev.publish(
        r,
        job.job_id,
        {
            "type": "error",
            "seq": 10_000,
            "message": "Internal judge error. The team has been notified; please resubmit.",
            "verdict": "IE",
        },
    )
    log.error("job dead-lettered", job_id=job.job_id, reason=reason)
