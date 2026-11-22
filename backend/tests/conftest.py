from __future__ import annotations

import os

os.environ.setdefault("SF_JWT_SECRET", "test-only-secret-" + "x" * 48)
os.environ["SF_ENV"] = "test"
os.environ.setdefault("SF_FRONTEND_ORIGIN", "http://app.test.local")

from collections.abc import AsyncIterator

import fakeredis
import pytest
from httpx import ASGITransport, AsyncClient

from app.core import db as dbmod
from app.core.config import get_settings
from app.core.redis import set_redis
from app.core.security import CSRF_COOKIE, hash_password
from app.models import Problem, TestCaseModel, User

BASE = "http://api.test.local"


@pytest.fixture
async def redis() -> AsyncIterator[fakeredis.FakeAsyncRedis]:
    r = fakeredis.FakeAsyncRedis(decode_responses=True)
    set_redis(r)
    yield r
    await r.flushall()
    set_redis(None)


@pytest.fixture
async def db(tmp_path: object) -> AsyncIterator[None]:
    dbmod.init_engine("sqlite+aiosqlite:///:memory:")
    async with dbmod.engine().begin() as conn:
        await conn.run_sync(dbmod.Base.metadata.create_all)
    yield
    await dbmod.engine().dispose()


@pytest.fixture
def settings() -> object:
    s = get_settings()
    return s


@pytest.fixture
async def app(db: None, redis: fakeredis.FakeAsyncRedis) -> object:
    from app.main import create_app

    return create_app()


class Client(AsyncClient):
    """httpx client that echoes the CSRF cookie like the real frontend does."""

    async def request(self, method: str, url: object, **kw: object):  # type: ignore[override]
        if method.upper() in ("POST", "PUT", "DELETE", "PATCH"):
            headers = dict(kw.pop("headers", None) or {})  # type: ignore[arg-type]
            tok = self.cookies.get(CSRF_COOKIE)
            if tok and "x-csrf-token" not in {k.lower() for k in headers}:
                headers["x-csrf-token"] = tok
            kw["headers"] = headers
        return await super().request(method, url, **kw)  # type: ignore[arg-type]


@pytest.fixture
async def make_client(app: object) -> AsyncIterator[object]:
    clients: list[Client] = []

    def factory() -> Client:
        c = Client(transport=ASGITransport(app=app), base_url=BASE)  # type: ignore[arg-type]
        clients.append(c)
        return c

    yield factory
    for c in clients:
        await c.aclose()


async def signup(client: Client, name: str = "alice", password: str = "correct-horse-1") -> dict[str, object]:
    r = await client.post(
        "/auth/signup", json={"email": f"{name}@example.com", "username": name, "password": password}
    )
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


@pytest.fixture
async def client(make_client: object) -> Client:
    c = make_client()  # type: ignore[operator]
    await signup(c)
    return c  # type: ignore[no-any-return]


@pytest.fixture
async def admin_client(make_client: object) -> Client:
    async with dbmod.sessionmaker()() as s:
        s.add(
            User(
                email="root@example.com",
                username="root",
                password_hash=hash_password("admin-pass-123"),
                role="admin",
            )
        )
        await s.commit()
    c = make_client()  # type: ignore[operator]
    r = await c.post("/auth/login", json={"login": "root", "password": "admin-pass-123"})
    assert r.status_code == 200
    return c  # type: ignore[no-any-return]


@pytest.fixture
async def problem(db: None) -> Problem:
    async with dbmod.sessionmaker()() as s:
        p = Problem(
            slug="sum",
            title="Sum",
            statement_md="Add **a** and b",
            difficulty="easy",
            tags=["math"],
            time_limit_ms=1000,
            memory_limit_mb=64,
        )
        p.tests = [
            TestCaseModel(ordinal=0, input="1 2\n", expected="3\n", is_sample=True),
            TestCaseModel(ordinal=1, input="40 2\n", expected="42\n", is_sample=False),
            TestCaseModel(
                ordinal=2, input="SECRET-HIDDEN-INPUT 1\n", expected="SECRET-EXPECTED\n", is_sample=False
            ),
        ]
        s.add(p)
        await s.commit()
        await s.refresh(p)
        return p
