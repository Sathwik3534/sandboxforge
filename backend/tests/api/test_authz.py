"""Authorization / IDOR tests: nobody sees what isn't theirs."""

from __future__ import annotations

from tests.conftest import Client, signup

SRC = {"problem_slug": "sum", "language": "python", "source": "a,b=map(int,input().split());print(a+b)"}


async def test_problem_detail_never_leaks_hidden_tests(make_client, problem) -> None:
    r = await make_client().get("/problems/sum")
    assert r.status_code == 200
    assert len(r.json()["samples"]) == 1
    assert "SECRET" not in r.text


async def test_non_admin_cannot_use_admin_api(client: Client, problem) -> None:
    for method, path in [
        ("get", "/admin/problems"),
        ("get", f"/admin/problems/{problem.id}"),
        ("delete", f"/admin/problems/{problem.id}"),
        ("get", "/admin/audit"),
        ("get", "/admin/queue"),
    ]:
        r = await getattr(client, method)(path)
        assert r.status_code == 403, (method, path)
    anon = Client(transport=client._transport, base_url=str(client.base_url))
    assert (await anon.get("/admin/problems")).status_code == 401


async def test_submission_idor(make_client, problem) -> None:
    alice: Client = make_client()
    await signup(alice, "alice")
    bob: Client = make_client()
    await signup(bob, "bob")
    sid = (await alice.post("/submissions", json=SRC)).json()["id"]

    assert (await alice.get(f"/submissions/{sid}")).json()["source"] == SRC["source"]
    for path in (
        f"/submissions/{sid}",
        f"/submissions/{sid}/events",
        f"/submissions/{sid}/runtime-distribution",
    ):
        r = await bob.get(path)
        assert r.status_code == 404, path  # 404 not 403: don't even confirm it exists
    assert all(s["id"] != sid for s in (await bob.get("/submissions")).json())
    # ?all=1 is admin-only; for a normal user it silently scopes to their own
    assert all(s["id"] != sid for s in (await bob.get("/submissions?all=1")).json())


async def test_admin_can_view_any_submission(make_client, admin_client: Client, problem) -> None:
    alice: Client = make_client()
    await signup(alice, "alice")
    sid = (await alice.post("/submissions", json=SRC)).json()["id"]
    r = await admin_client.get(f"/submissions/{sid}")
    assert r.status_code == 200 and r.json()["source"]


async def test_playground_idor(make_client, redis) -> None:
    alice: Client = make_client()
    await signup(alice, "alice")
    bob: Client = make_client()
    await signup(bob, "bob")
    job = (
        await alice.post("/playground", json={"language": "python", "source": "print(1)", "stdin": ""})
    ).json()["id"]
    assert (await alice.get(f"/playground/{job}")).status_code == 200
    assert (await bob.get(f"/playground/{job}")).status_code == 404
    assert (await bob.get(f"/playground/{job}/events")).status_code == 404


async def test_hidden_results_masked_in_submission(make_client, problem, redis) -> None:
    """Results persisted by the worker go through TestOutcome.public(), which masks hidden data."""
    from sfsandbox.judge import TestOutcome
    from sfsandbox.verdict import Verdict

    hidden = TestOutcome(
        index=2,
        verdict=Verdict.WRONG_ANSWER,
        time_ms=1,
        memory_kb=1,
        hidden=True,
        message="token 1: expected 'SECRET-EXPECTED'",
        stdout="leak",
        stderr="leak",
    )
    pub = hidden.public()
    assert pub["stdout"] == pub["stderr"] == pub["message"] == ""
    visible = TestOutcome(
        index=0,
        verdict=Verdict.WRONG_ANSWER,
        time_ms=1,
        memory_kb=1,
        hidden=False,
        message="m",
        stdout="o",
        stderr="e",
    )
    assert visible.public()["stdout"] == "o"


async def test_unpublished_problem_hidden_from_users(admin_client: Client, make_client, problem) -> None:
    body = (await admin_client.get(f"/admin/problems/{problem.id}")).json()
    body["is_published"] = False
    assert (await admin_client.put(f"/admin/problems/{problem.id}", json=body)).status_code == 200
    user: Client = make_client()
    await signup(user, "zed")
    assert (await user.get("/problems/sum")).status_code == 404
    assert all(p["slug"] != "sum" for p in (await user.get("/problems")).json())
    assert (await user.post("/submissions", json=SRC)).status_code == 404


async def test_admin_actions_are_audited(admin_client: Client) -> None:
    body = {
        "slug": "new-one",
        "title": "New",
        "statement_md": "x",
        "tests": [{"input": "1", "expected": "1"}],
    }
    assert (await admin_client.post("/admin/problems", json=body)).status_code == 201
    log = (await admin_client.get("/admin/audit")).json()
    assert log[0]["action"] == "problem.create" and log[0]["details"]["slug"] == "new-one"
