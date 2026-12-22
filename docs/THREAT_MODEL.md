# Threat model (STRIDE)

**Assets:** host machines (worker hosts especially), hidden test data and
reference outputs, user accounts and sessions, submission source code
(private to its author), judge availability, leaderboard integrity, admin
capabilities.

**Trust boundaries:** browser ↔ API (internet) · API ↔ Redis/Postgres
(private network) · worker ↔ Docker daemon (root-equivalent) · worker ↔
sandbox container (**hostile**) · admin-authored content ↔ other users'
browsers.

**Attackers:** anonymous internet users, authenticated users submitting
hostile code, a malicious/compromised admin account (limited), someone with
access to queue contents (defense in depth).

## Summary matrix

| # | Threat | STRIDE | Mitigation | Code / evidence |
|---|---|---|---|---|
| T1 | Sandbox escape to the host | E | fresh container, read-only rootfs, caps dropped, uid 10001, NNP, seccomp deny-list, no setuid binaries, optional gVisor | `sfsandbox/runner.py`, `images/*`, `docs/SANDBOX.md`, adversarial suite |
| T2 | Forging a verdict from inside the sandbox | T | privilege-split shim, `/sf` 0700, frame emitted after `kill -9 -1`, strict frame parser with exact lengths | `sfwrap.sh`, `protocol.py`, `test_inherited_fds…`, `test_forged_frame…` |
| T3 | Resource exhaustion by submissions (CPU, RAM, pids, disk, output) | D | pids/cpu/memory/ulimits/tmpfs caps, wall + CPU limits, output caps, worker hard deadline, orphan reaper | `limits.py`, `runner.py`, adversarial suite |
| T4 | Resource exhaustion of the platform (floods) | D | per-user + per-IP sliding-window rate limits, per-user max in-flight jobs, source/stdin size caps, duplicate throttle, queue backpressure (503 + Retry-After), Redis `noeviction` | `services/ratelimit.py`, `api/submissions.py::_abuse_checks`, `docker-compose.yml` |
| T5 | Queue poisoning / malformed jobs | T, D | jobs carry only an id; worker re-reads everything from Postgres; strict `Job.from_fields` validation; malformed entries go to DLQ without crashing; tests size-capped by worker | `services/queue.py`, `worker/consumer.py`, `worker/processor.py`, `test_poison_message…` |
| T6 | Duplicate / replayed jobs double-judging | T | enqueue idempotency key (SET NX), processing lock, `status=done` short-circuit, client idempotency keys | `queue.enqueue`, `Consumer.handle`, `test_duplicate_delivery…` |
| T7 | IDOR on submissions / playground runs | I | ownership check on every read, **404 not 403**, `?all=1` honoured only for admins, source returned only to owner/admin | `api/submissions.py::_owned`, `tests/api/test_authz.py` |
| T8 | Hidden test case leakage | I | only `is_sample` tests are serialized by the problem API; per-test results for hidden tests are masked (`stdout`, `stderr`, checker message) both live and persisted; `run` kind only executes samples | `api/problems.py`, `judge.TestOutcome.public`, `test_problem_detail_never_leaks…`, `test_hidden_results_masked…` |
| T9 | XSS via problem statements | T, E | Markdown never parses raw HTML; hast sanitized with an allow-list *before* KaTeX renders; `trust:false` in KaTeX; external links `noopener nofollow`; strict nonce CSP | `components/problem/markdown.tsx`, `middleware.ts` |
| T10 | XSS via program output / compiler output | T | always rendered as text nodes (React escaping), never `dangerouslySetInnerHTML`; API serves only JSON with `CSP: default-src 'none'` and `nosniff` | `verdict-panel.tsx`, `playground/page.tsx`, `app/main.py` |
| T11 | Credential stuffing / brute force | S | argon2id (OWASP params), per-IP and per-account login throttling, generic errors (no user enumeration), dummy hash for unknown users (timing) | `core/security.py`, `api/auth.py`, `test_login_wrong_password_is_generic` |
| T12 | Session theft / token replay | S | httpOnly + SameSite=Lax + Secure (prod) cookies; 15-min access JWT (HS256 pinned, `iss`/`typ`/`exp` required); refresh tokens opaque, stored hashed, **rotated** on use with **reuse detection revoking the family**; refresh cookie scoped to `/auth` | `core/security.py`, `api/auth.py::refresh`, `test_refresh_rotation_and_reuse_detection`, `test_tampered_jwt_rejected` |
| T13 | CSRF | S, T | double-submit token (`sf_csrf` cookie ↔ `X-CSRF-Token`) for cookie-authenticated unsafe requests, Origin check against the configured frontend origin, SameSite=Lax | `app/main.py::csrf_and_headers`, `test_csrf_required…`, `test_cross_origin_writes_blocked` |
| T14 | CORS abuse | I | single explicit allowed origin with credentials, limited methods/headers | `app/main.py` |
| T15 | SQL injection | T, I | SQLAlchemy ORM / bound parameters only; `LIKE` input stripped of wildcards | `api/*` |
| T16 | Admin abuse / repudiation | R | role check on every admin route, **audit log** (actor, action, target, details, IP) for create/update/delete/rerun/rebuild | `api/admin.py`, `models.AuditLog`, `test_admin_actions_are_audited` |
| T17 | Malicious custom checker (admin-authored) | E | custom checkers run **inside the sandbox** like user code, never in the worker process | `judge._custom_check` |
| T18 | Secrets exposure | I | secrets only via env (`.env.example` has placeholders), JWT secret required, refuses placeholder secret in production, docs/OpenAPI disabled in production | `core/config.py` |
| T19 | Worker compromise → host | E | API never executes code and has no Docker access (separate image without sandbox lib/CLI); workers on dedicated hosts; Docker socket isolation documented; containers labelled & reaped | `Dockerfile.api`, `Dockerfile.worker`, `docs/DEPLOY.md` |
| T20 | Metrics/info disclosure | I | API metrics are aggregate only; Caddy config blocks `/metrics` from the internet; Prometheus/Grafana bound to localhost | `infra/caddy/Caddyfile`, `docker-compose.yml` |
| T21 | Clickjacking / mixed content | T | `frame-ancestors 'none'`, `X-Frame-Options: DENY`, HSTS, `upgrade-insecure-requests` | `middleware.ts`, `next.config.ts`, `app/main.py` |
| T22 | Long-lived SSE connections exhausting the API | D | SSE streams time out after 5 min, heartbeats detect disconnects, ownership checked before subscribing | `api/submissions.py::_stream` |

## Residual risks (accepted, documented)

* **Kernel 0-days** reachable through allowed syscalls. Mitigation path: the
  gVisor runner, keeping worker hosts patched and dedicated.
* **Docker socket on worker hosts** is root-equivalent. A full worker
  compromise (which requires a sandbox escape *or* a bug in the frame parser)
  compromises that host. Hence: dedicated worker hosts, no secrets beyond
  `SF_DATABASE_URL`/`SF_REDIS_URL` on them, and rootless Docker/userns-remap
  recommended.
* **Side channels** (timing, cache) between concurrent sandboxes on one host.
* **Admin accounts** are powerful (they define tests). Their actions are
  audited, and they can't execute code outside the sandbox.

## Pentest log (2026-12)

Live attack run against the composed stack. Everything below was reproduced,
fixed and covered by `tests/api/test_pentest.py` or the Playwright suite.

| Finding | Fix |
|---|---|
| Open redirect after login via `?next=/\evil.com` | resolve the target and compare origins |
| Per-IP limits bypassed with a forged `X-Forwarded-For` | the header is only trusted from `FORWARDED_ALLOW_IPS` |
| Parallel requests exceeded the in-flight job cap | atomic slot reservation in Redis (Lua) |
| One refresh token used in parallel minted several sessions | atomic claim; browser tabs take turns with a lock |
| Hidden test data readable one byte at a time through the exit code | exit code and runtime-error message masked for hidden tests |
| Chunked bodies, and any body to `/admin`, dodged the 1 MB cap | received bytes are counted; 64 MB needs an admin token |
| `ADMIN` could be registered next to `admin` | case-insensitive username check |
| NUL bytes, lone surrogates, huge offsets, non-ASCII CSRF headers gave 500s | handled as client errors |
| Default secrets are public and ports were open to the LAN | ports bind to 127.0.0.1; production refuses placeholder admin passwords |
| Live-update streams had no concurrent cap per user | 10 per user |

Still open by design: a program can signal a little about hidden input through
its run time and memory use, which are shown to the user.
