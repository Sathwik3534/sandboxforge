# Decision log

Short ADR-style entries. Newest at the bottom.

## D1 - Monorepo layout
`backend/` (one Python project with three packages: `sfsandbox` runner library,
`app` FastAPI API, `worker` queue consumer), `frontend/` (Next.js),
`infra/` (Prometheus, Grafana, Caddy), `loadtest/`, `docs/`. One lockfile for
Python keeps API and worker on identical dependency versions; the **API image
strips `sfsandbox` and `worker`** and has no Docker CLI, so the API physically
cannot run user code.

## D2 - Sandbox: per-execution Docker containers driven through the CLI
Each compile step and each test case runs in a fresh `docker run --rm`
container (not one long-lived container per submission). Cost: ~250-400 ms
container start per test on Docker Desktop. Benefit: zero state can leak
between test cases (a submission can't cache answers in `/work` between tests),
and accounting per test is exact (cgroup counters start from zero).
Submissions stop at the first failing test, which bounds the cost.

We shell out to the `docker` CLI rather than docker-py: stdin streaming with
the SDK's attach socket is unreliable across platforms (npipe on Windows), the
CLI is the most battle-tested client, and swapping in `runsc` is one flag.

## D3 - In-container supervisor shim (`sfwrap`) with a privilege split
The container starts as uid 0 holding only `CAP_SETUID`, `CAP_SETGID`,
`CAP_KILL` (everything else dropped, NNP set). The shim drops to uid 10001 via
`setpriv` before exec'ing user code (setuid to non-zero clears all caps; the
adversarial suite asserts `CapEff/CapPrm == 0`). Why not run everything as one
non-root uid? Because then user code can open `/proc/<shim>/fd/1` (same uid) and
forge the result frame, signal the shim, or read staged files. The privilege
split makes the result channel unforgeable without relying on secrets.

`CAP_KILL` was added after the C++ fork-bomb test hung: without it uid 0 can't
signal uid-10001 processes, so stragglers couldn't be reaped (see git history).

## D4 - Time and memory from cgroup v2
CPU = delta of `cpu.stat:usage_usec` (all processes/threads in the container),
wall = `EPOCHREALTIME` deltas in the shim, memory = `memory.peak - memory.current
(before exec) - captured output bytes` (tmpfs pages are charged to the cgroup).
MLE = OOM-kill event **or** measured usage > limit **or** the runtime reports OOM
(JVM/Node/CPython catch it themselves). The container's cgroup limit carries
headroom for runtime overhead (JVM) and tmpfs I/O; the user-visible limit is
enforced on the measured value.

## D5 - Tightened seccomp = default-allow + explicit deny list
Docker can only apply one profile per container; we ship a deny-list profile
that covers everything Docker's default blocks for unprivileged containers plus
`ptrace`, `process_vm_*`, `pidfd_getfd`, `io_uring_*`, `userfaultfd`, `bpf`,
`perf_event_open`, keyrings, namespace-creating `clone` flags, `clone3` (ENOSYS
to force the inspectable `clone`), and every non-`AF_UNIX` socket family.
Caps are dropped on top, so this is defense in depth. gVisor ignores it (it has
its own filter).

## D6 - Verdict set includes OLE and IE
Beyond AC/WA/TLE/MLE/RE/CE we report **OLE** (output limit) and **IE**
(internal error, retried by the queue and never shown as the user's fault).

## D7 - Compile step for interpreted languages = syntax check
Python (`ast.parse`) and Node (`node --check`) get a compile step so syntax
errors surface as CE instead of RE on test 1, consistent with compiled langs.

## D8 - Queue: Redis Streams with two lanes
Two streams (`sf:q:submit`, `sf:q:playground`) consumed through consumer groups
so N workers share work and crashed workers' pending entries get reclaimed via
`XAUTOCLAIM`. Retries use a delayed ZSET with exponential backoff; after
`max_attempts` jobs land in a dead-letter stream. RQ/Celery were rejected:
Streams give us at-least-once + consumer groups + idempotency keys without
another framework, and the same Redis already serves pub/sub and rate limits.

## D9 - shadcn/ui components are vendored by hand
The shadcn CLI is interactive; we vendor the handful of primitives we use
(button, card, input, tabs, dialog, tooltip) in `src/components/ui` in shadcn's
style (Radix + CVA + tailwind-merge) and theme them with our own tokens.

## D10 - Monaco from a pinned CDN version, not bundled
Bundling `monaco-editor` into Next.js needs worker/CSS loader plumbing that
fights the App Router. We load Monaco 0.52.2 from jsDelivr via
`@monaco-editor/react`'s loader, lazily, on editor pages only, and allow that
single origin in the CSP. `monaco-vim`'s UMD build is aliased to a tiny shim
that forwards to the global `monaco` (its ESM build imports Monaco internals).
Trade-off: one third-party script origin; self-hosting the `min/vs` folder
under `/public` removes it (change one `loader.config` path + CSP entry).

## D11 - Nonce CSP via middleware
Strict `script-src 'nonce-…' 'strict-dynamic'` requires a per-request nonce,
so pages render dynamically. The landing page stays fast because it is mostly
server-rendered HTML with small client islands.

## D12 - Shake animations use animation controls, never `key` remounts
The first Playwright run caught that re-keying the login card to replay the
shake animation remounted the form and wiped the username field. All "replay
an animation" cases use `useAnimationControls` instead.

## D13 - Benchmarks measure the whole pipeline
`loadtest/bench.py` measures API → queue → worker → sandbox → verdict, as
observed by a client, while scaling compose workers 1 → 4. `loadtest/k6`
covers API-level load with a browse/judge mix. Abuse limits are lifted only
through `docker-compose.bench.yml`.

## D14 - Phase 7 scope
The gVisor runner is implemented (`GVisorRunner`, `SF_RUNNER=gvisor`) and
documented but not exercised in CI here (GitHub runners lack runsc). Contest
mode was not built; the leaderboard/penalty model and event stream are the
building blocks it would reuse.

## D15 - Performance pass findings (Lighthouse, mobile preset)
* The Framer Motion page-transition started every page at `opacity: 0`, so
  LCP waited for hydration (mobile LCP 3.7 s, perf 87). The entrance is now a
  transform-only CSS keyframe (a fade, even from 0.01, still delayed LCP
  under CPU throttling).
* That exposed real CLS that the invisible page had been hiding: (1) the
  navbar auth slot changed width when the skeleton was replaced, (2) the
  `geist` package font has no metric-matched fallback, so the headline
  rewrapped on font swap, (3) the fake terminal grew when the verdict line
  appeared. Fixes: fixed-width right-aligned auth slot, Geist via
  `next/font/google` with `display: optional` (a size-adjusted fallback still
  rewrapped the headline near a line boundary), reserved terminal height.
  Result: CLS 0, mobile perf 93 (stable over 3 runs), desktop 100.
* `react-resizable-panels` v4 imports React 19.2's `Activity`, which Next
  15's vendored React lacks (dev worked, `next build` failed) - pinned v3.
* Transitive advisories (postcss via Next, katex via remark-math, dompurify
  via monaco-editor) are pinned to patched versions with npm `overrides`;
  `npm audit --omit=dev` reports 0 vulnerabilities.

## D16 - Cybercore redesign and original missions
The violet/cyan glass look became cybercore: blue-black, electric cyan with
magenta fringing, HUD corner brackets, scanlines, square corners, Michroma
headings and JetBrains Mono for everything else. Almost all of it is
`styles/tokens.css` plus base rules in `globals.css`. The UI says Targets,
Console, Ranks and LVL 1-3; routes, API fields and verdict names are unchanged.
The 20 classic interview problems were replaced by 12 original missions;
`scripts/seed.py` deletes the old slugs (`RETIRED`) and their submissions, then
rebuilds the leaderboard. Problems added by admins are untouched.
