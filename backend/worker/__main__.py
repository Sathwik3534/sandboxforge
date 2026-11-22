from __future__ import annotations

import asyncio
import contextlib
import signal
import socket
import subprocess

import structlog
from prometheus_client import start_http_server

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.metrics import SANDBOX_EXEC
from app.core.redis import get_redis
from sfsandbox import Judge, load_languages, make_runner
from sfsandbox.__main__ import build_images
from worker.consumer import Consumer

log = structlog.get_logger("worker")


def _ensure_images(prefix: str, auto_build: bool) -> None:
    missing = [
        k
        for k, lang in load_languages().items()
        if subprocess.run(["docker", "image", "inspect", lang.image(prefix)], capture_output=True).returncode
    ]
    if not missing:
        return
    if not auto_build:
        raise SystemExit(f"runner images missing for {missing}; run `python -m sfsandbox build-images`")
    log.info("building missing runner images", languages=missing)
    if build_images(prefix, missing) != 0:
        raise SystemExit("failed to build runner images")


async def amain() -> None:
    s = get_settings()
    configure_logging("worker", json=s.env != "development")
    name = socket.gethostname()
    runner = make_runner(
        s.runner, owner=name, observer=lambda mode, secs: SANDBOX_EXEC.labels(mode).observe(secs)
    )
    # Orphan reaper on start: anything this worker owned before a crash/restart.
    reaped = await asyncio.to_thread(runner.reap_orphans)
    log.info("startup reap", reaped=reaped)
    await asyncio.to_thread(_ensure_images, s.sandbox_image_prefix, s.auto_build_images)
    start_http_server(s.worker_metrics_port)

    consumer = Consumer(s, get_redis(), Judge(runner, image_prefix=s.sandbox_image_prefix), name)
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        with contextlib.suppress(NotImplementedError):  # Windows dev
            loop.add_signal_handler(sig, consumer.stopping.set)
    await consumer.run()


def main() -> None:
    asyncio.run(amain())


if __name__ == "__main__":
    main()
