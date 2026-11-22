from __future__ import annotations

import uuid

from app.core.config import get_settings
from app.services import queue as q
from tests.conftest import Client, signup

SRC = {"problem_slug": "sum", "language": "python", "source": "a,b=map(int,input().split());print(a+b)"}


async def test_submission_is_queued(client: Client, problem, redis) -> None:
    r = await client.post("/submissions", json=SRC)
    assert r.status_code == 202
    body = r.json()
    assert body["status"] == "queued" and body["total"] == 3
    entries = await redis.xrange(q.stream_key("submit"))
    assert len(entries) == 1 and entries[0][1]["job_id"] == body["id"]
    assert await q.active_count(redis, entries[0][1]["user_id"]) == 1
    hist = await redis.lrange(f"sf:events:{body['id']}:log", 0, -1)
    assert '"queued"' in hist[0]


async def test_run_kind_uses_only_samples(client: Client, problem) -> None:
    r = await client.post("/submissions", json={**SRC, "kind": "run"})
    assert r.json()["total"] == 1


async def test_duplicate_submission_throttled(client: Client, problem) -> None:
    first = await client.post("/submissions", json=SRC)
    dup = await client.post("/submissions", json=SRC)
    assert dup.status_code == 409
    assert dup.json()["detail"]["submission_id"] == first.json()["id"]


async def test_idempotency_key_returns_same_submission(client: Client, problem, redis) -> None:
    key = uuid.uuid4().hex
    a = await client.post("/submissions", json={**SRC, "idempotency_key": key})
    b = await client.post("/submissions", json={**SRC, "idempotency_key": key})
    assert a.status_code == 202 and b.status_code == 200
    assert a.json()["id"] == b.json()["id"]
    assert len(await redis.xrange(q.stream_key("submit"))) == 1


async def test_source_size_cap(client: Client, problem) -> None:
    big = "#" * (get_settings().max_source_bytes + 1)
    assert (await client.post("/submissions", json={**SRC, "source": big})).status_code == 413


async def test_unknown_language_rejected(client: Client, problem) -> None:
    assert (await client.post("/submissions", json={**SRC, "language": "brainfuck"})).status_code == 422


async def test_max_concurrent_per_user(client: Client, problem) -> None:
    codes = []
    for i in range(get_settings().max_concurrent_per_user + 1):
        codes.append(
            (await client.post("/submissions", json={**SRC, "source": SRC["source"] + f"#{i}"})).status_code
        )
    assert codes[-1] == 429 and all(c == 202 for c in codes[:-1])


async def test_submit_rate_limit(make_client, problem, redis, monkeypatch) -> None:
    s = get_settings()
    monkeypatch.setattr(s, "max_concurrent_per_user", 100)
    c: Client = make_client()
    await signup(c, "spammer")
    codes = [
        (await c.post("/submissions", json={**SRC, "source": SRC["source"] + f"#{i}"})).status_code
        for i in range(s.submit_rate_per_min + 2)
    ]
    assert 429 in codes


async def test_backpressure_when_queue_full(client: Client, problem, redis, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "queue_max_depth", 1)
    await q.ensure_groups(redis)
    await redis.xadd(q.stream_key("submit"), {"job_id": "x" * 10, "kind": "submission", "user_id": "u"})
    r = await client.post("/submissions", json=SRC)
    assert r.status_code == 503 and r.headers["retry-after"]


async def test_history_and_problem_filters(client: Client, problem) -> None:
    await client.post("/submissions", json=SRC)
    await client.post("/submissions", json={**SRC, "kind": "run"})
    assert len((await client.get("/submissions")).json()) == 1
    assert len((await client.get("/submissions?kind=all")).json()) == 2
    assert len((await client.get("/submissions?problem=nope")).json()) == 0


async def test_problem_list_and_languages(make_client, problem) -> None:
    c: Client = make_client()
    probs = (await c.get("/problems")).json()
    assert probs[0]["slug"] == "sum" and probs[0]["solved"] is False
    langs = {lang["key"] for lang in (await c.get("/languages")).json()}
    assert {"python", "cpp", "java", "javascript"} <= langs
    assert (await c.get("/problems?difficulty=hard")).json() == []
