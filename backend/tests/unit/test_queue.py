"""Queue + worker lifecycle with a fake judge: success, retries, DLQ, poison, idempotency."""

from __future__ import annotations

import json
import time
import uuid

import pytest

from app.core import db as dbmod
from app.core.config import get_settings
from app.models import Problem, Submission, TestCaseModel, User
from app.services import leaderboard as lb
from app.services import queue as q
from sfsandbox.judge import InfraError, JudgeReport, PlaygroundResult, TestOutcome
from sfsandbox.verdict import Verdict
from worker.consumer import Consumer


class FakeJudge:
    def __init__(self, outcomes: list[object]) -> None:
        self.outcomes = outcomes
        self.calls = 0
        self.runner = self

    def reap_orphans(self, **_: object) -> int:
        return 0

    def judge(self, **kw: object) -> JudgeReport:
        self.calls += 1
        nxt = self.outcomes.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        on_event = kw["on_event"]
        on_event({"type": "compiling"})  # type: ignore[operator]
        on_event({"type": "running", "index": 0, "total": 1})  # type: ignore[operator]
        assert isinstance(nxt, Verdict)
        rep = JudgeReport(verdict=nxt, total=1)
        rep.tests.append(TestOutcome(0, nxt, 12.0, 2048, hidden=True))
        return rep

    def run_playground(self, **kw: object) -> PlaygroundResult:
        self.calls += 1
        return PlaygroundResult(Verdict.ACCEPTED, "hi\n", "", "", 1.0, 100, 0, False)


@pytest.fixture
async def seeded(db: None) -> tuple[User, Problem]:
    async with dbmod.sessionmaker()() as s:
        u = User(email="w@example.com", username="worker_user", password_hash="x")
        p = Problem(slug="p", title="P", statement_md="s", tests=[TestCaseModel(input="1", expected="1")])
        s.add_all([u, p])
        await s.commit()
        return u, p


async def _submit(r, user: User, problem: Problem) -> str:
    async with dbmod.sessionmaker()() as s:
        sub = Submission(
            user_id=user.id,
            problem_id=problem.id,
            language="python",
            source="print(1)",
            source_sha256="0" * 64,
            total=1,
        )
        s.add(sub)
        await s.commit()
        sid = str(sub.id)
    await q.mark_active(r, str(user.id), sid)
    await q.enqueue(r, q.Job(job_id=sid, kind="submission", user_id=str(user.id)))
    return sid


async def _drain(consumer: Consumer) -> None:
    while True:
        got = await consumer.next_job()
        if got is None:
            return
        await consumer.handle(*got)


async def _sub(sid: str) -> Submission:
    async with dbmod.sessionmaker()() as s:
        sub = await s.get(Submission, uuid.UUID(sid))
        assert sub
        return sub


async def test_happy_path_updates_db_events_and_leaderboard(redis, seeded) -> None:
    user, problem = seeded
    await q.ensure_groups(redis)
    sid = await _submit(redis, user, problem)
    c = Consumer(get_settings(), redis, FakeJudge([Verdict.ACCEPTED]), "w1")  # type: ignore[arg-type]
    await _drain(c)
    sub = await _sub(sid)
    assert sub.status == "done" and sub.verdict == "AC" and sub.passed == 1
    assert sub.results[0]["stdout"] == ""  # hidden test masked when persisted
    events = [json.loads(e) for e in await redis.lrange(f"sf:events:{sid}:log", 0, -1)]
    assert [e["type"] for e in events][-1] == "done"
    seqs = [e["seq"] for e in events]
    assert seqs == sorted(seqs) and len(set(seqs)) == len(seqs)
    assert await q.active_count(redis, str(user.id)) == 0
    assert (await lb.top(redis))[0]["username"] == "worker_user"
    groups = await redis.xinfo_groups(q.stream_key("submit"))
    assert groups[0]["pending"] == 0  # acked


async def test_infra_failure_retries_with_backoff_then_succeeds(redis, seeded) -> None:
    user, problem = seeded
    await q.ensure_groups(redis)
    sid = await _submit(redis, user, problem)
    judge = FakeJudge([InfraError("docker hiccup"), Verdict.ACCEPTED])
    c = Consumer(get_settings(), redis, judge, "w1")  # type: ignore[arg-type]
    await _drain(c)
    assert await redis.zcard(q.DELAYED) == 1
    # fast-forward: make the retry due
    member = (await redis.zrange(q.DELAYED, 0, -1))[0]
    assert json.loads(member)["attempt"] == "1"
    await redis.zadd(q.DELAYED, {member: time.time() - 1})
    assert await q.promote_due(redis) == 1
    await _drain(c)
    assert judge.calls == 2
    assert (await _sub(sid)).verdict == "AC"


async def test_exhausted_retries_go_to_dead_letter_and_surface_ie(redis, seeded) -> None:
    user, problem = seeded
    await q.ensure_groups(redis)
    sid = await _submit(redis, user, problem)
    n = get_settings().job_max_attempts
    c = Consumer(get_settings(), redis, FakeJudge([InfraError("x")] * n), "w1")  # type: ignore[arg-type]
    for _ in range(n):
        await _drain(c)
        for m in await redis.zrange(q.DELAYED, 0, -1):
            await redis.zadd(q.DELAYED, {m: 0})
        await q.promote_due(redis)
    sub = await _sub(sid)
    assert sub.status == "failed" and sub.verdict == "IE"
    dead = await redis.xrange(q.DEAD)
    assert len(dead) == 1 and dead[0][1]["job_id"] == sid
    events = await redis.lrange(f"sf:events:{sid}:log", 0, -1)
    assert '"error"' in events[-1]
    assert await q.active_count(redis, str(user.id)) == 0


async def test_poison_message_is_dead_lettered_not_fatal(redis, seeded) -> None:
    await q.ensure_groups(redis)
    for bad in (
        {"job_id": "../../etc", "kind": "submission"},
        {"kind": "rm -rf"},
        {"job_id": "a" * 20, "kind": "x"},
    ):
        await redis.xadd(q.stream_key("submit"), bad)
    c = Consumer(get_settings(), redis, FakeJudge([]), "w1")  # type: ignore[arg-type]
    await _drain(c)
    assert len(await redis.xrange(q.DEAD)) == 3


async def test_duplicate_delivery_is_idempotent(redis, seeded) -> None:
    user, problem = seeded
    await q.ensure_groups(redis)
    sid = await _submit(redis, user, problem)
    # the same job delivered twice (e.g. retried enqueue after a network blip)
    await redis.xadd(q.stream_key("submit"), q.Job(sid, "submission", str(user.id)).to_fields())
    judge = FakeJudge([Verdict.ACCEPTED, Verdict.WRONG_ANSWER])
    c = Consumer(get_settings(), redis, judge, "w1")  # type: ignore[arg-type]
    await _drain(c)
    assert judge.calls == 1
    assert (await _sub(sid)).verdict == "AC"


async def test_enqueue_is_idempotent(redis) -> None:
    job = q.Job("abcdefgh-1234", "submission", "u")
    assert await q.enqueue(redis, job) is True
    assert await q.enqueue(redis, job) is False
    assert await redis.xlen(q.stream_key("submit")) == 1


async def test_lane_priority_with_fairness(redis, seeded) -> None:
    await q.ensure_groups(redis)
    for i in range(6):
        await redis.xadd(
            q.stream_key("submit"), {"job_id": f"submit-{i:04d}", "kind": "submission", "user_id": "u"}
        )
        await redis.xadd(
            q.stream_key("playground"), {"job_id": f"playg-{i:04d}", "kind": "playground", "user_id": "u"}
        )
    c = Consumer(get_settings(), redis, FakeJudge([]), "w1")  # type: ignore[arg-type]
    lanes = [(await c.next_job())[0] for _ in range(8)]  # type: ignore[index]
    assert lanes.count("playground") == 6 and lanes.count("submit") == 2
    assert lanes[3] == "submit"  # every 4th pick prefers submissions


async def test_playground_job(redis, db) -> None:
    await q.ensure_groups(redis)
    await redis.hset(
        "sf:pg:11111111-2222", mapping={"user_id": "u", "language": "python", "source": "x", "stdin": ""}
    )
    await q.enqueue(redis, q.Job("11111111-2222", "playground", "u"))
    c = Consumer(get_settings(), redis, FakeJudge([]), "w1")  # type: ignore[arg-type]
    await _drain(c)
    data = await redis.hgetall("sf:pg:11111111-2222")
    assert data["status"] == "done" and json.loads(data["result"])["stdout"] == "hi\n"
