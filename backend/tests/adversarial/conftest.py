from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Iterator

import pytest

from sfsandbox import DockerRunner, Judge, load_languages

PREFIX = os.environ.get("SF_SANDBOX_IMAGE_PREFIX", "sandboxforge/runner")


def _docker_ready() -> str | None:
    if not shutil.which("docker"):
        return "docker CLI not installed"
    if subprocess.run(["docker", "info"], capture_output=True, timeout=30).returncode != 0:
        return "docker daemon not reachable"
    for key, lang in load_languages().items():
        img = lang.image(PREFIX)
        if subprocess.run(["docker", "image", "inspect", img], capture_output=True).returncode != 0:
            return f"runner image {img} missing (python -m sfsandbox build-images)"
    return None


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    reason = None
    for item in items:
        if "adversarial" in str(item.fspath):
            item.add_marker(pytest.mark.sandbox)
            if reason is None:
                reason = _docker_ready() or ""
            if reason:
                item.add_marker(pytest.mark.skip(reason=reason))


@pytest.fixture(scope="session")
def runner() -> Iterator[DockerRunner]:
    r = DockerRunner(owner=f"pytest-{os.getpid()}")
    yield r
    # Host impact check: nothing we started may outlive the suite.
    leftover = r.reap_orphans()
    assert leftover == 0, f"{leftover} sandbox containers were left behind"


@pytest.fixture(scope="session")
def judge(runner: DockerRunner) -> Judge:
    return Judge(runner, image_prefix=PREFIX)
