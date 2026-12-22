<div align="center">

<img src="frontend/public/icon.svg" width="72" alt="SandboxForge logo" />

# SandboxForge

**A cybercore code-testing site built around a hardened, disposable sandbox,
queue-based horizontal scaling, and a UI that is actually nice to use.**

Python · C++20 · Java 21 · Node 22 &nbsp;|&nbsp; FastAPI · Redis Streams · Postgres · Docker/gVisor · Next.js · Framer Motion

</div>

---

<p align="center">
  <img src="docs/img/landing-dark.jpg" alt="SandboxForge landing page: hero headline and a live terminal that types a solution and shows it accepted" width="100%" />
</p>

<p align="center">
  <img src="docs/img/workspace-accepted.jpg" alt="Problem workspace: statement, Monaco editor and the live verdict timeline showing 9 of 9 tests passed, Accepted, with confetti" width="100%" />
</p>

<table>
  <tr>
    <td width="50%"><img src="docs/img/problems.jpg" alt="Problem list with difficulty badges, tags and acceptance rates" /></td>
    <td width="50%"><img src="docs/img/landing-light.jpg" alt="Landing page in the light theme" /></td>
  </tr>
  <tr>
    <td align="center"><sub>12 original missions with topics and live survival rates</sub></td>
    <td align="center"><sub>Light theme (animated theme switch)</sub></td>
  </tr>
</table>

## What & why

Running strangers' code is the hard part of an online judge. SandboxForge
treats every submission as hostile: each compile step and **each test case**
runs in a fresh, read-only, capability-less, network-less container whose only
output channel is a frame written by a privilege-separated supervisor *after*
all user processes are dead. An adversarial test suite (fork bombs, memory and
output bombs, network probes, symlink tricks, ptrace, frame forgery, …) runs
in CI to prove it.

Around that core sits a production-shaped platform:

* **Live verdicts** - queued → compiling → test 3/9 … streamed over SSE, with
  per-test chips, confetti on Accepted, a shake and the failing case on errors,
  time/memory progress rings and a runtime distribution ("beats 87%").
* **Horizontal scaling** - stateless workers in a Redis Streams consumer group
  with two priority lanes, idempotent jobs, jittered retries, a dead-letter
  queue, crash recovery and backpressure. `docker compose up --scale worker=4`.
* **Platform security** - argon2id, rotating refresh tokens with reuse
  detection, CSRF double-submit + Origin checks, strict nonce CSP, sanitized
  Markdown/KaTeX, IDOR-proof submission access, audit log. See the
  [threat model](docs/THREAT_MODEL.md).
* **Product** - 12 original cyber missions (XOR dead drops, port-scan detection,
  packet reassembly, bytecode emulation, bridge finding, …), playground,
  leaderboard with animated rank changes, GitHub-style activity heatmap,
  command palette (<kbd>Ctrl</kbd>+<kbd>K</kbd>), Monaco with Vim mode, admin
  panel with a test-case editor.

## Architecture

```mermaid
flowchart LR
    B[Browser<br/>Next.js · Monaco] -- HTTPS --> C[Caddy]
    C --> FE[Next.js]
    C -- /api --> API[FastAPI<br/>auth · limits · enqueue · SSE]
    API --> PG[(Postgres)]
    API <--> R[(Redis<br/>Streams · pub/sub · rate limits)]
    W[Workers ×N<br/>consumer group] <--> R
    W --> PG
    W -- docker run --> S[[Sandbox container<br/>per compile / per test]]
```

The API never executes code (its image doesn't contain the sandbox library or
a Docker client). Details: [ARCHITECTURE.md](docs/ARCHITECTURE.md) ·
[SANDBOX.md](docs/SANDBOX.md) · [DECISIONS.md](docs/DECISIONS.md).

## Quickstart

Requires Docker (with cgroup v2 - any recent Docker Desktop or Linux host).

```bash
cp .env.example .env            # optional: defaults work for local dev
docker compose up -d --build    # postgres, redis, migrate+seed, api, worker, frontend
open http://localhost:3000      # admin: admin@sandboxforge.dev / value of SF_ADMIN_PASSWORD
```

The first worker start builds the four runner images (~1-3 min). Then:

```bash
docker compose up -d --scale worker=4                         # scale out
docker compose --profile observability up -d                  # Prometheus :9090, Grafana :3001
uv run --project backend python loadtest/smoke.py              # end-to-end smoke test
```

### Development

```bash
# backend (Python 3.12 via uv)
cd backend && uv sync
uv run python -m sfsandbox build-images      # runner images
uv run pytest                                # unit + API + adversarial (needs Docker)
uv run ruff check . && uv run mypy sfsandbox app worker
uv run python -m scripts.verify_seed         # every reference solution → AC in the real sandbox

# frontend
cd frontend && npm ci && npm run dev         # http://localhost:3000
npm run lint && npm run typecheck && npx playwright test
node scripts/screenshots.mjs                 # re-capture the README screenshots (stack must be running)
```

## Benchmarks

Measured end to end (client submit → verdict observed by the client) with
`loadtest/bench.py` on one machine (16 vCPU, Docker Desktop/WSL2, 7.4 GB VM),
2 judge slots per worker, a burst of 48 Python submissions to
`reverse-words`, a problem since replaced (1 compile + 7 test containers each = 384 sandboxes per run):

<!-- BENCH:START -->
| workers | judge slots | submissions/s | sandboxed tests/s | speed-up | p50 verdict latency | p95 verdict latency | accepted |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 2 | **0.515** | 3.61 | 1.00× | 47.67 s | 87.25 s | 48/48 |
| 2 | 4 | **0.891** | 6.24 | 1.73× | 29.17 s | 51.97 s | 48/48 |
| 3 | 6 | **1.186** | 8.3 | 2.30× | 22.83 s | 38.35 s | 48/48 |
| 4 | 8 | **1.33** | 9.31 | 2.58× | 20.48 s | 33.98 s | 48/48 |

Latencies are for a **48-submission burst arriving at once**, so they are dominated by queueing (the last job waits behind 47 others); an isolated submission to this problem gets its verdict in ~3-4 s. Scaling is near-linear up to 3 workers and flattens at 4: all workers share **one Docker Desktop daemon**, which serializes part of each container's create/start/remove. Spreading workers over several hosts (see `docs/DEPLOY.md`) removes that shared bottleneck. Raw data: `loadtest/results/bench.json`.
<!-- BENCH:END -->

<img src="docs/benchmarks.svg" alt="Throughput and p95 latency from 1 to 4 workers" width="640" />

Each test case is a fresh container, so throughput is bounded by container
churn (~0.35-0.6 s per `docker run` on Docker Desktop). On a Linux host the
per-container overhead is lower; gVisor roughly doubles it.

### Lighthouse (production build)

<!-- LH:START -->
| Page | Performance | Accessibility | Best practices | SEO | LCP | TBT | CLS |
|---|---:|---:|---:|---:|---:|---:|---:|
| Landing `/` (mobile, throttled) | **93** | 100 | 76 | 100 | 3.0 s | 143 ms | 0.000 |
| Landing `/` (desktop) | **100** | 100 | 75 | 100 | 0.6 s | 0 ms | 0.000 |
| Problems `/problems` (mobile) | **98** | 100 | 76 | 100 | 2.4 s | 46 ms | 0.000 |

Lighthouse 12 in a Linux container (`loadtest/lighthouse/Dockerfile`) against `next start`. Best practices is capped at ~76 only because the local run is plain HTTP (no HTTPS/HTTP2 and the browser ignores COOP on insecure origins); behind Caddy those audits pass. Mobile performance was stable at 93 over three runs. Raw reports: `loadtest/results/lighthouse-*.json`.
<!-- LH:END -->

## Security design

| Layer | Highlights |
|---|---|
| Sandbox | fresh container per test, read-only rootfs, tmpfs scratch, `--cap-drop ALL`, uid 10001 via `setpriv`, NNP, tightened seccomp (no ptrace/unshare/io_uring/bpf/inet sockets), `--network none`, pids/CPU/memory/fsize/stack limits, wall + CPU timeouts, output caps, unforgeable result frame, orphan reaper |
| Queue | jobs carry only ids, strict validation, DLQ for poison messages, idempotent processing |
| API | argon2id, JWT (15 min) + rotating refresh with reuse detection, CSRF + Origin checks, rate limits per user/IP/account, max in-flight per user, body/source caps, IDOR → 404, hidden tests never serialized, audit log |
| Web | nonce CSP with `strict-dynamic`, sanitized Markdown before KaTeX, output rendered as text, HSTS, `frame-ancestors 'none'` |

Full STRIDE analysis with code references: [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md).

## Repository layout

```
backend/
  sfsandbox/      sandbox library: runner, shim (images/sfwrap.sh), seccomp, limits, judge, checkers
  app/            FastAPI: api/, core/ (config, security, db), services/ (queue, events, ratelimit, leaderboard)
  worker/         queue consumer + verdict pipeline
  seed/ scripts/  problem set, seed + verification scripts
  tests/          unit/, api/, adversarial/
frontend/src/     app/ (routes), components/ (ui/, problem/, landing/, …), styles/tokens.css, lib/
infra/            prometheus, grafana (dashboard JSON), caddy
loadtest/         bench.py (scaling), k6/api-load.js, smoke.py
docs/             ARCHITECTURE, SANDBOX, THREAT_MODEL, DEPLOY, DECISIONS
```

## CI

GitHub Actions: ruff · mypy (strict) · bandit · pip-audit · pytest ·
**adversarial sandbox suite on a real Docker daemon** (+ orphan check) ·
ESLint · `tsc` · `next build` · `npm audit` · Playwright e2e against the
composed stack.

## Deploying

A single cheap VPS with Caddy for HTTPS, and untrusted-code workers on separate
hosts: [docs/DEPLOY.md](docs/DEPLOY.md).
