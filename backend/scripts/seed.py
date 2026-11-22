"""Idempotent seed: admin user + the problem set (upserted by slug).

SF_ADMIN_EMAIL=... SF_ADMIN_PASSWORD=... python -m scripts.seed
"""

from __future__ import annotations

import asyncio
import random
import sys

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.db import sessionmaker
from app.core.security import hash_password
from app.models import Problem, TestCaseModel, User
from seed.problems import PROBLEMS, Spec


def build_tests(spec: Spec) -> list[TestCaseModel]:
    rng = random.Random(f"sandboxforge:{spec.slug}")
    tests: list[TestCaseModel] = []
    for i, (inp, expl) in enumerate(spec.samples):
        tests.append(
            TestCaseModel(
                ordinal=i, input=inp, expected=spec.solve(inp) + "\n", is_sample=True, explanation=expl
            )
        )
    for inp in spec.gen(rng):
        tests.append(
            TestCaseModel(ordinal=len(tests), input=inp, expected=spec.solve(inp) + "\n", is_sample=False)
        )
    return tests


async def seed() -> None:
    s = get_settings()
    async with sessionmaker()() as db:
        if s.admin_password:
            admin = await db.scalar(select(User).where(User.email == s.admin_email.lower()))
            if admin is None:
                db.add(
                    User(
                        email=s.admin_email.lower(),
                        username="admin",
                        role="admin",
                        password_hash=hash_password(s.admin_password),
                    )
                )
                print(f"created admin {s.admin_email}")
        else:
            print("SF_ADMIN_PASSWORD not set: skipping admin user", file=sys.stderr)

        for spec in PROBLEMS:
            p = await db.scalar(
                select(Problem).options(selectinload(Problem.tests)).where(Problem.slug == spec.slug)
            )
            if p is None:
                p = Problem(slug=spec.slug)
                db.add(p)
            p.title, p.statement_md, p.difficulty, p.tags = (
                spec.title,
                spec.statement.strip(),
                spec.difficulty,
                spec.tags,
            )
            p.time_limit_ms, p.memory_limit_mb, p.checker = (
                spec.time_limit_ms,
                spec.memory_limit_mb,
                spec.checker,
            )
            p.starter_code, p.is_published = spec.starter, True
            p.tests = build_tests(spec)
            print(f"  {spec.slug:<40} {len(p.tests):>3} tests")
        await db.commit()
    print(f"seeded {len(PROBLEMS)} problems")


if __name__ == "__main__":
    asyncio.run(seed())
