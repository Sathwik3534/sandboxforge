# Architecture

```mermaid
flowchart LR
    subgraph Browser
      UI[Next.js app<br/>Monaco · Framer Motion]
    end
    subgraph Web tier
      C[Caddy<br/>TLS · /api routing]
      FE[Next.js server<br/>nonce CSP]
      API[FastAPI<br/>auth · problems · submissions<br/>rate limits · backpressure]
      PG[(Postgres<br/>users · problems · tests<br/>submissions · audit log)]
      R[(Redis<br/>Streams queue · pub/sub<br/>rate limits · leaderboard)]
    end
    subgraph Worker hosts
      W1[worker ×N<br/>consumer group]
      D[Docker / gVisor]
      S1[[sandbox<br/>compile]]
      S2[[sandbox<br/>test 1..N]]
    end
    UI -- HTTPS --> C
    C --> FE
    C -- /api --> API
    UI -. SSE .-> API
    API --> PG
    API -- XADD / SUBSCRIBE --> R
    W1 -- XREADGROUP / PUBLISH --> R
    W1 --> PG
    W1 -- docker run --> D
    D --> S1 & S2
```

## Request flow: submitting a solution

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant A as API
    participant R as Redis
    participant P as Postgres
    participant W as Worker
    participant S as Sandbox
    B->>A: POST /submissions (cookie + CSRF)
    A->>R: rate limits, in-flight count, queue depth
    A->>P: INSERT submission (queued)
    A->>R: SET NX idempotency · XADD sf:q:submit · PUBLISH queued
    A-->>B: 202 {id}
    B->>A: GET /submissions/{id}/events (SSE)
    A->>R: SUBSCRIBE + replay event log
    W->>R: XREADGROUP (playground lane first, 1-in-4 fairness)
    W->>R: SET lock NX EX
    W->>P: load submission + tests, status=compiling
    W->>S: compile container (frame: artifact tar)
    loop each test (stop at first failure)
      W->>S: fresh run container (stdin = test input)
      S-->>W: SFRAME1 (cpu, wall, mem, exit, stdout)
      W->>R: PUBLISH test_result
      R-->>A: message
      A-->>B: SSE event → chip fills green/red
    end
    W->>P: verdict + per-test results (hidden masked)
    W->>R: leaderboard ZADD · PUBLISH done · XACK
    A-->>B: SSE done → confetti / shake
```

## Components

| Component | Responsibility | Scales by |
|---|---|---|
| **Next.js frontend** | UI, nonce-based CSP, static assets | stateless replicas |
| **FastAPI API** | auth, validation, abuse controls, enqueue, SSE relay. **Never runs user code**; its image has no sandbox library and no Docker CLI. | stateless replicas |
| **Postgres** | source of truth (users, problems, tests, submissions, refresh tokens, audit log) | vertical / read replicas |
| **Redis** | job streams, retry ZSET, DLQ, pub/sub + event log for SSE replay, rate limiting, in-flight sets, leaderboard ZSET | vertical (single node is plenty) |
| **Worker** | consumes jobs, drives the sandbox, writes verdicts, publishes progress | `--scale worker=N`, more hosts |
| **sfsandbox** | runner abstraction, frame protocol, limits, checkers, judge pipeline | (library) |

## Queue design

* **Two lanes** (`sf:q:playground`, `sf:q:submit`) in one consumer group
  `workers`. Workers prefer the interactive playground lane but every 4th pick
  prefers submissions, so neither starves.
* **At-least-once with idempotency:** enqueue is guarded by `SET NX` per
  `(job, attempt)`; processing takes a lock; a submission already `done` is
  acknowledged without re-judging.
* **Retries:** infrastructure failures (`InfraError`: docker errors, protocol
  violations, hard timeouts) are re-scheduled into a ZSET with jittered
  exponential backoff; a Lua script atomically promotes due items, so every
  worker can run the scheduler safely.
* **Dead letters:** after `SF_JOB_MAX_ATTEMPTS` the job goes to `sf:q:dead`,
  the submission becomes `IE` and an `error` event unblocks the UI.
* **Crash recovery:** entries pending longer than the visibility timeout are
  `XAUTOCLAIM`ed by live workers; a per-job claim counter dead-letters jobs
  that repeatedly kill workers.
* **Backpressure:** the API refuses new work with `503 Retry-After` when the
  backlog (lag + pending + delayed) exceeds `SF_QUEUE_MAX_DEPTH`.

## Live updates

Workers `PUBLISH` every event to `sf:events:{id}` and append it to a capped
list (`…:log`, 1 h TTL). The SSE endpoint subscribes **first**, then replays
the log, then streams live messages, de-duplicating by `seq`. Clients that
reconnect (EventSource auto-retry with backoff) also dedupe by `seq`. A
finished submission returns a single `snapshot` event from Postgres.

## Data model

```mermaid
erDiagram
    USER ||--o{ SUBMISSION : makes
    USER ||--o{ REFRESH_TOKEN : has
    USER ||--o{ AUDIT_LOG : "acts in"
    PROBLEM ||--o{ TEST_CASE : has
    PROBLEM ||--o{ SUBMISSION : receives
    USER { uuid id; string email; string username; string password_hash; string role }
    REFRESH_TOKEN { uuid id; uuid family_id; string token_hash; datetime used_at; bool revoked }
    PROBLEM { int id; string slug; text statement_md; int time_limit_ms; int memory_limit_mb; string checker }
    TEST_CASE { int id; int ordinal; text input; text expected; bool is_sample }
    SUBMISSION { uuid id; string kind; string language; string status; string verdict; json results }
    AUDIT_LOG { int id; string action; string target; json details; string ip }
```

## Observability

* **Logs:** structlog JSON with `service` and `request_id` (propagated as
  `X-Request-ID`).
* **Metrics** (Prometheus): `sf_queue_depth{lane}`, `sf_verdicts_total`,
  `sf_verdict_latency_seconds`, `sf_judge_seconds{language}`,
  `sf_sandbox_exec_seconds{mode}`, `sf_worker_busy_slots`/`sf_worker_slots`
  (utilization), retries, dead letters, orphans reaped, rejected submissions by
  reason, HTTP latency/status.
* **Dashboard:** `infra/grafana/dashboards/sandboxforge.json`, provisioned
  automatically (`docker compose --profile observability up -d`, then
  http://localhost:3001).

## Frontend

* **Design system:** every color/space/radius/shadow/motion token lives in
  `src/styles/tokens.css` (+ `src/lib/motion.ts` for Framer Motion) and is
  exposed to Tailwind via `@theme`. Components never hard-code colors.
* **Motion:** Framer Motion via `LazyMotion` (features code-split), all
  animations respect `prefers-reduced-motion` (`MotionConfig reducedMotion`,
  CSS media query, confetti disabled).
* **Performance:** the landing page is a server component with small client
  islands; Monaco is loaded only on editor pages; fonts are self-hosted via
  `next/font` (no layout shift).
