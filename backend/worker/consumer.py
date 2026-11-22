"""Queue consumer: weighted lane priority, bounded concurrency, retries with
backoff, dead-lettering, crash recovery (XAUTOCLAIM) and orphan reaping."""

from __future__ import annotations

import asyncio
import socket
from typing import Any

import structlog
from redis.asyncio import Redis

from app.core.config import Settings
from app.core.metrics import DEAD_LETTERS, JOBS, ORPHANS_REAPED, RETRIES, WORKER_BUSY, WORKER_SLOTS
from app.services import queue as q
from sfsandbox import Judge
from sfsandbox.judge import InfraError
from worker.processor import mark_failed, process_playground, process_submission

log = structlog.get_logger("worker")

# Lane preference: interactive playground runs are tiny and latency-sensitive, so
# they go first - except every 4th pick prefers submissions so they never starve.
FAIRNESS_EVERY = 4


class Consumer:
    def __init__(self, settings: Settings, r: Redis, judge: Judge, consumer_name: str | None = None) -> None:
        self.s = settings
        self.r = r
        self.judge = judge
        self.name = consumer_name or socket.gethostname()
        self.sem = asyncio.Semaphore(settings.worker_concurrency)
        self.busy = 0
        self.picks = 0
        self.stopping = asyncio.Event()
        self.tasks: set[asyncio.Task[None]] = set()
        WORKER_SLOTS.set(settings.worker_concurrency)

    # ------------------------------------------------------------------ reading
    async def _read(
        self, lanes: list[q.Lane], block_ms: int | None
    ) -> tuple[q.Lane, str, dict[str, Any]] | None:
        streams = {q.stream_key(lane): ">" for lane in lanes}
        resp = await self.r.xreadgroup(q.GROUP, self.name, streams, count=1, block=block_ms)
        for stream, entries in resp or []:
            for msg_id, fields in entries:
                lane: q.Lane = "playground" if stream.endswith("playground") else "submit"
                return lane, msg_id, fields
        return None

    async def next_job(self) -> tuple[q.Lane, str, dict[str, Any]] | None:
        self.picks += 1
        order: list[q.Lane] = ["playground", "submit"]
        if self.picks % FAIRNESS_EVERY == 0:
            order.reverse()
        for lane in order:
            got = await self._read([lane], None)
            if got:
                return got
        return await self._read(order, 2000)

    # ------------------------------------------------------------------ handling
    async def handle(self, lane: q.Lane, msg_id: str, fields: dict[str, Any]) -> None:
        stream = q.stream_key(lane)
        try:
            job = q.Job.from_fields(fields)
        except (ValueError, KeyError) as exc:
            # queue poisoning / malformed entry: never crash the worker on it
            await self.r.xadd(
                q.DEAD, {"raw": str(fields)[:500], "reason": f"malformed: {exc}"}, maxlen=10_000
            )
            await self.r.xack(stream, q.GROUP, msg_id)
            DEAD_LETTERS.labels(lane).inc()
            return

        lock = f"sf:job:{job.job_id}:lock"
        if not await self.r.set(lock, self.name, nx=True, ex=self.s.job_visibility_timeout_s):
            log.info("job already locked by another worker; skipping duplicate", job_id=job.job_id)
            await self.r.xack(stream, q.GROUP, msg_id)
            return

        self.busy += 1
        WORKER_BUSY.set(self.busy)
        outcome = "ok"
        try:
            if job.kind == "submission":
                await process_submission(self.judge, self.r, job)
            else:
                await process_playground(self.judge, self.r, job)
        except InfraError as exc:
            outcome = await self._retry_or_dead(job, lane, f"infra: {exc}")
        except Exception as exc:
            log.exception("job crashed", job_id=job.job_id)
            outcome = await self._retry_or_dead(job, lane, f"crash: {type(exc).__name__}: {exc}")
        finally:
            await self.r.xack(stream, q.GROUP, msg_id)
            await self.r.delete(lock)
            await q.mark_inactive(self.r, job.user_id, job.job_id)
            self.busy -= 1
            WORKER_BUSY.set(self.busy)
            JOBS.labels(lane, outcome).inc()

    async def _retry_or_dead(self, job: q.Job, lane: q.Lane, reason: str) -> str:
        if job.attempt + 1 < self.s.job_max_attempts:
            await q.schedule_retry(self.r, job)
            await q.mark_active(self.r, job.user_id, job.job_id)
            RETRIES.labels(lane).inc()
            log.warning(
                "job failed; retry scheduled", job_id=job.job_id, attempt=job.attempt + 1, reason=reason
            )
            return "retry"
        await q.dead_letter(self.r, job, reason)
        await mark_failed(self.r, job, reason)
        DEAD_LETTERS.labels(lane).inc()
        return "dead"

    # ------------------------------------------------------------------ loops
    async def run(self) -> None:
        await q.ensure_groups(self.r)
        log.info("worker started", consumer=self.name, concurrency=self.s.worker_concurrency)
        housekeeping = asyncio.create_task(self._housekeeping())
        try:
            while not self.stopping.is_set():
                await self.sem.acquire()
                try:
                    got = await self.next_job()
                except Exception:
                    self.sem.release()
                    log.exception("queue read failed; backing off")
                    await asyncio.sleep(1)
                    continue
                if got is None:
                    self.sem.release()
                    continue
                task = asyncio.create_task(self.handle(*got))
                self.tasks.add(task)
                task.add_done_callback(self._done)
        finally:
            housekeeping.cancel()
            if self.tasks:  # graceful shutdown: let in-flight jobs finish
                await asyncio.wait(self.tasks, timeout=60)

    def _done(self, task: asyncio.Task[None]) -> None:
        self.tasks.discard(task)
        self.sem.release()

    async def _housekeeping(self) -> None:
        ticks = 0
        while True:
            try:
                await q.promote_due(self.r)
                await self._reclaim_stale()
                if ticks % 12 == 0:  # ~ once a minute
                    n = await asyncio.to_thread(
                        self.judge.runner.reap_orphans, older_than_s=600, all_owners=True
                    )  # type: ignore[call-arg]
                    if n:
                        ORPHANS_REAPED.inc(n)
            except Exception:
                log.exception("housekeeping failed")
            ticks += 1
            await asyncio.sleep(5)

    async def _reclaim_stale(self) -> None:
        """Entries delivered to a worker that died mid-job are re-processed here."""
        idle_ms = self.s.job_visibility_timeout_s * 1000
        for lane in q.LANES:
            stream = q.stream_key(lane)
            res = await self.r.xautoclaim(
                stream, q.GROUP, self.name, min_idle_time=idle_ms, start_id="0-0", count=10
            )
            claimed = res[1] if res else []
            for msg_id, fields in claimed:
                if not fields:
                    continue
                claims = await self.r.incr(f"sf:job:{fields.get('job_id')}:claims")
                await self.r.expire(f"sf:job:{fields.get('job_id')}:claims", 86400)
                if claims >= self.s.job_max_attempts:
                    try:
                        job = q.Job.from_fields(fields)
                        await q.dead_letter(self.r, job, "worker died repeatedly while processing")
                        await mark_failed(self.r, job, "reclaimed too many times")
                    except (ValueError, KeyError):
                        pass
                    await self.r.xack(stream, q.GROUP, msg_id)
                    DEAD_LETTERS.labels(lane).inc()
                    continue
                log.warning("reclaimed stale job", job_id=fields.get("job_id"), lane=lane)
                await self.sem.acquire()
                task = asyncio.create_task(self.handle(lane, msg_id, fields))
                self.tasks.add(task)
                task.add_done_callback(self._done)
