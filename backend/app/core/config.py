from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configuration comes from the environment (SF_*). No secrets in code."""

    model_config = SettingsConfigDict(env_prefix="SF_", env_file=None, extra="ignore")

    env: Literal["development", "test", "production"] = "development"
    jwt_secret: str = Field(min_length=32)
    jwt_issuer: str = "sandboxforge"
    access_ttl_s: int = 15 * 60
    refresh_ttl_s: int = 14 * 24 * 3600

    database_url: str = "postgresql+asyncpg://sandboxforge:sandboxforge@localhost:5432/sandboxforge"
    redis_url: str = "redis://localhost:6379/0"

    frontend_origin: str = "http://localhost:3000"
    cookie_secure: bool = False
    cookie_domain: str | None = None
    #: set to "/api" when the API is served under a path prefix (Caddy same-origin setup)
    cookie_path_prefix: str = ""
    #: request body caps (Caddy enforces the same at the edge)
    max_body_bytes: int = 1024 * 1024
    max_admin_body_bytes: int = 64 * 1024 * 1024
    #: if set, /metrics requires "Authorization: Bearer <token>"
    metrics_token: str | None = None
    sse_rate_per_min: int = 120

    admin_email: str = "admin@sandboxforge.dev"
    admin_password: str = ""  # required by the seed script; never defaulted

    # abuse controls
    max_source_bytes: int = 64 * 1024
    max_stdin_bytes: int = 256 * 1024
    max_concurrent_per_user: int = 2
    submit_rate_per_min: int = 12
    run_rate_per_min: int = 30
    ip_rate_per_min: int = 120
    auth_rate_per_min: int = 10
    duplicate_window_s: int = 30
    queue_max_depth: int = 5000

    # worker
    runner: Literal["docker", "gvisor"] = "docker"
    worker_concurrency: int = 2
    worker_metrics_port: int = 9100
    sandbox_image_prefix: str = "sandboxforge/runner"
    auto_build_images: bool = False
    job_max_attempts: int = 3
    job_visibility_timeout_s: int = 180

    @field_validator("jwt_secret", "admin_password")
    @classmethod
    def _no_placeholder_secret_in_prod(cls, v: str, info: object) -> str:
        if "change-me" in v and _env_is_prod():
            raise ValueError("placeholder secrets are not allowed in production: set your own value")
        return v

    @property
    def is_prod(self) -> bool:
        return self.env == "production"


def _env_is_prod() -> bool:
    import os

    return os.environ.get("SF_ENV") == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
