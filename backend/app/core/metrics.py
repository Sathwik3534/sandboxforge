from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram

# ---- API ----
HTTP_REQUESTS = Counter("sf_http_requests_total", "HTTP requests", ["method", "route", "status"])
HTTP_LATENCY = Histogram(
    "sf_http_request_seconds",
    "HTTP latency",
    ["method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)
SUBMISSIONS_CREATED = Counter(
    "sf_submissions_created_total", "Submissions accepted by the API", ["kind", "language"]
)
REJECTED = Counter("sf_submissions_rejected_total", "Submissions rejected by abuse controls", ["reason"])
QUEUE_DEPTH = Gauge("sf_queue_depth", "Jobs waiting or in flight per lane", ["lane"])

# ---- Worker ----
JOBS = Counter("sf_jobs_total", "Jobs processed", ["lane", "outcome"])
VERDICTS = Counter("sf_verdicts_total", "Final verdicts", ["verdict", "language", "kind"])
RUN_LATENCY = Histogram(
    "sf_judge_seconds",
    "Wall time to judge one job (compile + all tests)",
    ["lane", "language"],
    buckets=(0.25, 0.5, 1, 2, 3, 5, 8, 13, 20, 30, 60),
)
VERDICT_LATENCY = Histogram(
    "sf_verdict_latency_seconds",
    "Enqueue-to-verdict latency",
    ["lane"],
    buckets=(0.5, 1, 2, 3, 5, 8, 13, 20, 30, 60, 120),
)
SANDBOX_EXEC = Histogram(
    "sf_sandbox_exec_seconds",
    "One sandbox container lifecycle",
    ["mode"],
    buckets=(0.1, 0.25, 0.5, 0.75, 1, 1.5, 2, 3, 5, 10),
)
WORKER_BUSY = Gauge("sf_worker_busy_slots", "Busy judge slots in this worker")
WORKER_SLOTS = Gauge("sf_worker_slots", "Total judge slots in this worker")
RETRIES = Counter("sf_job_retries_total", "Jobs scheduled for retry", ["lane"])
DEAD_LETTERS = Counter("sf_dead_letters_total", "Jobs moved to the dead-letter queue", ["lane"])
ORPHANS_REAPED = Counter("sf_orphans_reaped_total", "Orphan sandbox containers removed")
