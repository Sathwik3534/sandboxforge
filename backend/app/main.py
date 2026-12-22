from __future__ import annotations

import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api import admin, auth, community, problems, submissions
from app.api.deps import token_from
from app.core.config import get_settings
from app.core.db import engine
from app.core.logging import configure_logging
from app.core.metrics import HTTP_LATENCY, HTTP_REQUESTS, QUEUE_DEPTH
from app.core.redis import get_redis
from app.core.security import (
    ACCESS_COOKIE,
    CSRF_COOKIE,
    CSRF_HEADER,
    REFRESH_COOKIE,
    csrf_matches,
    decode_access_token,
)
from app.services import queue as q

log = structlog.get_logger("api")
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}

API_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-site",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    # The API only serves JSON / SSE; nothing here should ever render as a document.
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
    "Cache-Control": "no-store",
}


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    await q.ensure_groups(get_redis())
    yield


def create_app() -> FastAPI:
    s = get_settings()
    configure_logging("api", json=s.env != "development")
    app = FastAPI(
        title="SandboxForge API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None if s.is_prod else "/docs",
        redoc_url=None,
        openapi_url=None if s.is_prod else "/openapi.json",
    )

    app.add_middleware(BodyLimit)

    # Text no database or encoder can hold (NUL bytes, lone surrogates) and out-of-range
    # numbers are bad input, not server errors.
    @app.exception_handler(UnicodeEncodeError)
    async def bad_text(_: Request, __: UnicodeEncodeError) -> Response:
        return JSONResponse({"detail": "Invalid characters in input"}, status_code=422)

    @app.exception_handler(DBAPIError)
    async def bad_value(_: Request, exc: DBAPIError) -> Response:
        if str(getattr(exc.orig, "sqlstate", None) or "").startswith(
            "22"
        ):  # SQLSTATE class 22: data exception
            return JSONResponse({"detail": "Invalid value in input"}, status_code=422)
        raise exc

    @app.middleware("http")
    async def csrf_and_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        structlog.contextvars.bind_contextvars(request_id=rid)
        start = time.perf_counter()

        if request.method in UNSAFE:
            origin = request.headers.get("origin")
            if origin and origin != s.frontend_origin:
                return _deny("Cross-origin request blocked", rid)
            # Double-submit CSRF token whenever the request is authenticated by cookies.
            # (Bearer-token clients are not CSRF-able: browsers never attach that header.)
            cookie_auth = ACCESS_COOKIE in request.cookies or REFRESH_COOKIE in request.cookies
            bearer = request.headers.get("authorization", "").lower().startswith("bearer ")
            if (
                cookie_auth
                and not bearer
                and not csrf_matches(request.cookies.get(CSRF_COOKIE), request.headers.get(CSRF_HEADER))
            ):
                return _deny("CSRF token missing or invalid", rid)

        response = await call_next(request)
        for k, v in API_SECURITY_HEADERS.items():
            response.headers.setdefault(k, v)
        if s.cookie_secure:
            response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        response.headers["X-Request-ID"] = rid

        route = request.scope.get("route")
        path = getattr(route, "path", "unmatched")
        elapsed = time.perf_counter() - start
        HTTP_REQUESTS.labels(request.method, path, str(response.status_code)).inc()
        HTTP_LATENCY.labels(request.method, path).observe(elapsed)
        if path not in ("/metrics", "/healthz"):
            log.info(
                "request",
                method=request.method,
                path=path,
                status=response.status_code,
                ms=round(elapsed * 1000, 1),
            )
        structlog.contextvars.unbind_contextvars("request_id")
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[s.frontend_origin],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["content-type", CSRF_HEADER, "x-request-id", "authorization"],
        max_age=600,
    )

    for r in (auth.router, problems.router, submissions.router, community.router, admin.router):
        app.include_router(r)

    @app.get("/healthz", include_in_schema=False)
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz", include_in_schema=False)
    async def readyz() -> dict[str, str]:
        async with engine().connect() as conn:
            await conn.execute(text("SELECT 1"))
        await get_redis().ping()
        return {"status": "ready"}

    @app.get("/metrics", include_in_schema=False)
    async def metrics(request: Request) -> Response:
        if s.metrics_token and not csrf_matches(
            f"Bearer {s.metrics_token}", request.headers.get("authorization")
        ):
            return JSONResponse({"detail": "Forbidden"}, status_code=403)
        for lane, n in (await q.queue_depth(get_redis())).items():
            QUEUE_DEPTH.labels(lane).set(n)
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.get("/queue/stats")
    async def queue_stats() -> dict[str, int]:
        return await q.queue_depth(get_redis())

    return app


class BodyLimit:
    """Caps the bytes actually received, so chunked bodies can't dodge the limit."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in UNSAFE:
            return await self.app(scope, receive, send)
        s = get_settings()
        limit = s.max_body_bytes
        if scope["path"].startswith("/admin"):  # large test data, but only from a signed admin token
            claims = decode_access_token(token_from(Request(scope)) or "")
            if claims and claims.get("role") == "admin":
                limit = s.max_admin_body_bytes
        seen = 0

        async def capped() -> Message:
            nonlocal seen
            msg = await receive()
            seen += len(msg.get("body", b""))
            if seen > limit:
                raise HTTPException(413, "Request body too large")
            return msg

        await self.app(scope, capped, send)


def _deny(msg: str, rid: str) -> Response:
    return JSONResponse(
        {"detail": msg}, status_code=403, headers={**API_SECURITY_HEADERS, "X-Request-ID": rid}
    )


app = create_app()
