from __future__ import annotations

from app.core.security import ACCESS_COOKIE, CSRF_COOKIE, REFRESH_COOKIE
from tests.conftest import Client, signup


async def test_signup_sets_httponly_cookies_and_me_works(make_client) -> None:
    c: Client = make_client()
    r = await c.post(
        "/auth/signup", json={"email": "Bob@Example.com", "username": "bob", "password": "hunter2-hunter2"}
    )
    assert r.status_code == 201
    assert r.json()["email"] == "bob@example.com"
    set_cookie = r.headers.get_list("set-cookie")
    access = next(h for h in set_cookie if h.startswith(ACCESS_COOKIE))
    refresh = next(h for h in set_cookie if h.startswith(REFRESH_COOKIE))
    csrf = next(h for h in set_cookie if h.startswith(CSRF_COOKIE))
    assert "httponly" in access.lower() and "samesite=lax" in access.lower()
    assert "httponly" in refresh.lower() and "path=/auth" in refresh.lower()
    assert "httponly" not in csrf.lower()  # readable by JS for double-submit
    me = await c.get("/auth/me")
    assert me.status_code == 200 and me.json()["username"] == "bob"
    assert "password" not in me.text and "argon2" not in me.text


async def test_duplicate_signup_and_weak_input_rejected(make_client) -> None:
    c: Client = make_client()
    await signup(c, "carol")
    r = await c.post(
        "/auth/signup", json={"email": "carol@example.com", "username": "carol2", "password": "x" * 10}
    )
    assert r.status_code == 409
    r = await c.post("/auth/signup", json={"email": "d@example.com", "username": "d!", "password": "short"})
    assert r.status_code == 422


async def test_login_wrong_password_is_generic(make_client) -> None:
    c: Client = make_client()
    await signup(c, "dave")
    bad = await make_client().post("/auth/login", json={"login": "dave", "password": "nope-nope"})
    unknown = await make_client().post("/auth/login", json={"login": "nobody", "password": "nope-nope"})
    assert bad.status_code == unknown.status_code == 401
    assert bad.json() == unknown.json()  # no user enumeration
    ok = await make_client().post(
        "/auth/login", json={"login": "dave@example.com", "password": "correct-horse-1"}
    )
    assert ok.status_code == 200


async def test_refresh_rotation_and_reuse_detection(make_client) -> None:
    c: Client = make_client()
    await signup(c, "erin")
    old_refresh = c.cookies.get(REFRESH_COOKIE)
    r1 = await c.post("/auth/refresh")
    assert r1.status_code == 200
    new_refresh = c.cookies.get(REFRESH_COOKIE)
    assert new_refresh and new_refresh != old_refresh

    # An attacker replays the stolen, already-rotated token...
    thief: Client = make_client()
    thief.cookies.set(REFRESH_COOKIE, old_refresh, path="/auth")
    thief.cookies.set(CSRF_COOKIE, "t")
    r2 = await thief.post("/auth/refresh", headers={"x-csrf-token": "t"})
    assert r2.status_code == 401 and "reuse" in r2.json()["detail"]
    # ...which revokes the whole family, including the legit user's newest token.
    r3 = await c.post("/auth/refresh")
    assert r3.status_code == 401


async def test_logout_revokes(make_client) -> None:
    c: Client = make_client()
    await signup(c, "frank")
    token = c.cookies.get(REFRESH_COOKIE)
    assert (await c.post("/auth/logout")).status_code == 204
    replay: Client = make_client()
    replay.cookies.set(REFRESH_COOKIE, token, path="/auth")
    replay.cookies.set(CSRF_COOKIE, "t")
    assert (await replay.post("/auth/refresh", headers={"x-csrf-token": "t"})).status_code == 401


async def test_csrf_required_for_cookie_auth(client: Client, problem) -> None:
    body = {"problem_slug": "sum", "language": "python", "source": "print(3)"}
    r = await client.post("/submissions", json=body, headers={"x-csrf-token": "forged"})
    assert r.status_code == 403 and "CSRF" in r.json()["detail"]


async def test_cross_origin_writes_blocked(client: Client) -> None:
    r = await client.post("/auth/logout", headers={"origin": "https://evil.example"})
    assert r.status_code == 403


async def test_tampered_jwt_rejected(make_client) -> None:
    c: Client = make_client()
    await signup(c, "gina")
    tok = c.cookies.get(ACCESS_COOKIE)
    head, payload, sig = tok.split(".")
    forged = f"{head}.{payload}.{sig[:-2]}AA"
    r = await make_client().get("/auth/me", headers={"authorization": f"Bearer {forged}"})
    assert r.status_code == 401
    none_alg = "eyJhbGciOiJub25lIiwidHlwIjoiSldUIn0." + payload + "."
    assert (
        await make_client().get("/auth/me", headers={"authorization": f"Bearer {none_alg}"})
    ).status_code == 401


async def test_login_rate_limited(make_client) -> None:
    c: Client = make_client()
    codes = [
        (await c.post("/auth/login", json={"login": "ghost", "password": "x"})).status_code for _ in range(12)
    ]
    assert 429 in codes


async def test_security_headers(make_client) -> None:
    r = await make_client().get("/healthz")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "default-src 'none'" in r.headers["content-security-policy"]
    assert r.headers["x-frame-options"] == "DENY"


async def test_oversized_body_rejected_before_parsing(client) -> None:
    r = await client.post(
        "/submissions",
        content=b"{" + b" " * (2 * 1024 * 1024) + b"}",
        headers={"content-type": "application/json"},
    )
    assert r.status_code == 413


async def test_metrics_token(make_client, monkeypatch) -> None:
    from app.core.config import get_settings

    c = make_client()
    assert (await c.get("/metrics")).status_code == 200
    monkeypatch.setattr(get_settings(), "metrics_token", "s3cret-token")
    assert (await c.get("/metrics")).status_code == 403
    assert (await c.get("/metrics", headers={"authorization": "Bearer s3cret-token"})).status_code == 200
