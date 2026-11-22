from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

Difficulty = Literal["easy", "medium", "hard"]
CheckerKind = Literal["exact", "whitespace", "float", "custom"]


class SignupIn(BaseModel):
    email: EmailStr
    username: str = Field(pattern=r"^[A-Za-z0-9_]{3,32}$")
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    login: str = Field(min_length=3, max_length=254, description="email or username")
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    email: str
    username: str
    role: str
    created_at: datetime


class SampleOut(BaseModel):
    input: str
    expected: str
    explanation: str | None = None


class ProblemSummary(BaseModel):
    slug: str
    title: str
    difficulty: Difficulty
    tags: list[str]
    solved: bool = False
    attempted: bool = False
    acceptance: float | None = None


class ProblemDetail(ProblemSummary):
    id: int
    statement_md: str
    time_limit_ms: int
    memory_limit_mb: int
    checker: CheckerKind
    samples: list[SampleOut]
    starter_code: dict[str, str]


class TestCaseIn(BaseModel):
    input: str = Field(max_length=8 * 1024 * 1024)
    expected: str = Field(max_length=8 * 1024 * 1024)
    is_sample: bool = False
    explanation: str | None = Field(default=None, max_length=4000)


class ProblemIn(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=80)
    title: str = Field(min_length=1, max_length=160)
    statement_md: str = Field(min_length=1, max_length=100_000)
    difficulty: Difficulty = "easy"
    tags: list[str] = Field(default_factory=list, max_length=12)
    time_limit_ms: int = Field(default=1000, ge=100, le=10_000)
    memory_limit_mb: int = Field(default=256, ge=16, le=1024)
    checker: CheckerKind = "whitespace"
    checker_source: str | None = Field(default=None, max_length=64_000)
    float_tolerance: float = Field(default=1e-6, gt=0, le=1)
    starter_code: dict[str, str] = Field(default_factory=dict)
    is_published: bool = True
    tests: list[TestCaseIn] = Field(default_factory=list, max_length=200)

    @field_validator("tags")
    @classmethod
    def _tags(cls, v: list[str]) -> list[str]:
        return [t.strip().lower()[:32] for t in v if t.strip()]


class AdminProblemOut(ProblemIn):
    id: int
    tests: list[TestCaseIn]  # type: ignore[assignment]


class SubmissionIn(BaseModel):
    problem_slug: str = Field(max_length=80)
    language: str = Field(max_length=16)
    source: str = Field(min_length=1)
    kind: Literal["submit", "run"] = "submit"
    idempotency_key: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{8,64}$")


class SubmissionOut(BaseModel):
    id: uuid.UUID
    problem_slug: str
    problem_title: str
    username: str
    kind: str
    language: str
    status: str
    verdict: str | None
    passed: int
    total: int
    time_ms: float | None
    memory_kb: int | None
    compile_output: str | None
    results: list[dict[str, Any]]
    created_at: datetime
    finished_at: datetime | None
    source: str | None = None


class SubmissionListItem(BaseModel):
    id: uuid.UUID
    problem_slug: str
    problem_title: str
    kind: str
    language: str
    status: str
    verdict: str | None
    time_ms: float | None
    memory_kb: int | None
    created_at: datetime


class PlaygroundIn(BaseModel):
    language: str = Field(max_length=16)
    source: str = Field(min_length=1)
    stdin: str = ""


class JobOut(BaseModel):
    id: str
    status: str


class LanguageOut(BaseModel):
    key: str
    display_name: str
    monaco: str
    template: str


class LeaderboardRow(BaseModel):
    rank: int
    username: str
    solved: int
    penalty: int


class HeatmapDay(BaseModel):
    date: str
    count: int


class ProfileOut(BaseModel):
    username: str
    joined: datetime
    solved: int
    submissions: int
    acceptance: float
    rank: int | None
    by_difficulty: dict[str, int]
    languages: dict[str, int]
    heatmap: list[HeatmapDay]
    recent: list[SubmissionListItem]
