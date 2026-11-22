# The sandbox

> **Goal:** run arbitrary, hostile programs in Python, C++, Java and JavaScript
> with accurate time/memory accounting, a verdict that can't be forged, and
> **no observable effect outside a throwaway container**.

The sandbox is a standalone library (`backend/sfsandbox`) with no dependency on
the API, database or queue. The worker imports it; the API image does not even
contain it.

```
worker (Python)                         sandbox container (fresh per execution)
──────────────────                      ───────────────────────────────────────────────
DockerRunner.execute()                  PID 1  tini           (reaps zombies)
  build outer tar  ──── stdin ────▶     PID 2  sfwrap (uid 0, caps: SETUID SETGID KILL)
  docker run --rm …                       ├─ untar trusted inputs  → /sf   (0700, root)
                                          ├─ untar payload AS 10001 → /work (tmpfs)
                                          ├─ timeout -s KILL wall ─▶ setpriv --reuid 10001
                                          │                            └─ env -i … USER CODE
                                          ├─ kill -9 -1 (reap stragglers)
  parse_frame() ◀──── stdout ─────        └─ emit ONE frame: SFRAME1 k=v…\n<stdout><stderr><artifact>
```

## Lifecycle of a submission

1. **Compile step** (`mode=compile`, looser limits: 15 s CPU / 30 s wall /
   768 MiB / 64 pids / 2 CPUs). The source is written by *us* under a fixed
   name from the language registry (`main.cpp`, `Main.java`…) - users never
   choose file names. For interpreted languages the compile step is a syntax
   check (`ast.parse`, `node --check`) so syntax errors become *Compile Error*.
   Build products matching the language's artifact globs are tarred **by the
   sandbox user** and returned in the frame.
2. **Run steps**: one *fresh* container per test case. The artifact tar is
   extracted as uid 10001 into a new tmpfs, the test input becomes stdin.
   Nothing survives between tests, so a submission can't cache answers or
   tamper with later runs.
3. Submissions stop at the first failing test (standard judge behaviour, and it
   bounds the cost of hostile submissions).

## Controls and why each exists

| Control | Where | Threat it addresses |
|---|---|---|
| Fresh container per compile/test, `--rm` | `runner.py` | state leakage between tests/users, persistence |
| `--read-only` rootfs | `runner.py` | tampering with runtimes, planting binaries |
| tmpfs `/work` (size-capped, `nosuid,nodev`, uid 10001) | `runner.py` | disk exhaustion, setuid/device tricks |
| tmpfs `/tmp` `noexec`, `/sf` `0700` root-only | `runner.py` | running dropped payloads, reading staged inputs |
| `--network none` + seccomp: only `AF_UNIX` sockets | `runner.py`, `seccomp.json` | exfiltration, SSRF to metadata/Redis/Postgres |
| `--cap-drop ALL` (+ SETUID/SETGID/KILL for the shim only) | `runner.py` | kernel attack surface behind capabilities |
| user code as **uid 10001** via `setpriv` (r/e/s uid all 10001 ⇒ caps cleared) | `sfwrap.sh` | privilege, signalling or ptracing the supervisor |
| `no-new-privileges`; image has **no setuid binaries** | `runner.py`, `Dockerfile` | privilege escalation via setuid helpers |
| Tightened seccomp profile (deny-list, see below) | `images/seccomp.json` | ptrace, namespace creation, io_uring, bpf, keyrings… |
| `--pids-limit` (32-96 per language) | `runner.py` | fork bombs |
| `--cpus`, `RLIMIT_CPU`, `timeout -s KILL` wall clock | `runner.py`, `sfwrap.sh` | infinite loops, sleeping forever |
| `--memory` = `--memory-swap` (no swap), `oom_score_adj=1000` on user code | `runner.py`, `sfwrap.sh` | memory bombs; OOM killer targets user code, not the shim |
| `RLIMIT_FSIZE` on stdout/stderr files + capped frame | `sfwrap.sh`, `protocol.py` | huge / zip-bomb output, log flooding |
| `RLIMIT_STACK` 64 MiB, `RLIMIT_CORE` 0, `RLIMIT_NOFILE` 256 | `sfwrap.sh` | deep recursion, core dumps, fd exhaustion |
| `--ipc none`, `--log-driver none`, `--init` | `runner.py` | shared memory side channels, daemon log disk fill, zombies |
| **Worker-side** hard deadline (wall + 20 s) then `docker rm -f` | `runner.py` | a wedged container / daemon hiccup |
| Read cap on container stdout (header + caps) | `runner.py` | a misbehaving container flooding the worker |
| Labels + **orphan reaper** on start and every minute | `runner.py`, `worker/consumer.py` | leaked containers after crashes |
| Clamped `Limits` | `limits.py` | a bad problem config asking for unbounded resources |

### Why a uid-0 shim at all?

If the supervisor ran as the *same* uid as user code, user code could open
`/proc/<shim>/fd/1` (the container's real stdout), write a fake verdict frame,
signal the shim, or read its staged files. With the split:

* `/sf` (inputs, captured output) is `0700` root - unreadable by user code, and
  `DAC_OVERRIDE` is **not** granted, so even root can't be tricked into following
  a user-planted symlink into it;
* the shim holds only `CAP_SETUID`, `CAP_SETGID` (to drop to 10001) and
  `CAP_KILL` (to reap uid-10001 stragglers - found by the fork-bomb test);
* the frame is written **only after** `kill -9 -1` has removed every other
  process, so nothing can interleave with it.

`test_inherited_fds_cannot_reach_container_stdout`,
`test_forged_frame_in_stdout_is_just_output` and
`test_cannot_signal_or_trace_supervisor` prove these properties.

### Seccomp

Docker accepts a single profile per container. Ours is default-allow with a
deny list (`errno` rather than kill, so runtimes fail gracefully):

* everything Docker's default denies for unprivileged containers (mount,
  kexec, modules, clock setting, swapon, reboot, …);
* **cross-process access**: `ptrace`, `process_vm_readv/writev`,
  `pidfd_getfd`, `process_madvise`, `kcmp`;
* **namespace escape primitives**: `unshare`, `setns`, and `clone` with any
  `CLONE_NEW*` flag; `clone3` returns `ENOSYS` so glibc falls back to the
  inspectable `clone`;
* **kernel attack surface**: `io_uring_*`, `bpf`, `perf_event_open`,
  `userfaultfd`, keyrings, `open_by_handle_at`;
* **network**: `socket`/`socketpair` for any family other than `AF_UNIX`.

## Measuring time and memory

All numbers come from the container's own cgroup v2 (`cgroupns=private`):

* **CPU** = Δ `cpu.stat:usage_usec` around the program (all threads/processes);
* **wall** = Δ `$EPOCHREALTIME` in the shim (no fork needed);
* **memory** = `memory.peak − memory.current(before exec) − bytes of captured
  output` (tmpfs pages are charged to the cgroup, so we subtract what we
  stored on the program's behalf);
* **OOM** = Δ `memory.events:oom_kill`.

The cgroup limit includes headroom (JVM overhead, captured I/O); the
*user-visible* limit is enforced on the measured value. Verdicts:

| Verdict | Condition (first match wins) |
|---|---|
| MLE | OOM-kill event, measured memory > limit, or runtime OOM marker (`MemoryError`, `OutOfMemoryError`, `heap out of memory`, `bad_alloc`) |
| TLE | CPU ≥ limit, wall ≥ limit, or `SIGXCPU` |
| OLE | stdout reached `RLIMIT_FSIZE`, or `SIGXFSZ` |
| RE | non-zero exit / fatal signal |
| AC / WA | checker result (`exact`, `whitespace`, `float` abs+rel tolerance, or a **custom Python checker that itself runs in the sandbox**) |
| CE | compile step failed, timed out or OOMed |
| IE | infrastructure failure (never the user's fault; retried by the queue) |

## Adversarial suite

`backend/tests/adversarial/test_sandbox_escape.py` (26 tests, runs in CI on a
real Docker daemon):

fork bombs (C++/Python) · pid limit · infinite loops (3 languages) · sleep
forever · memory bombs (Python/C++/Java) · huge stdout · zip-bomb output (4 GiB
attempted) · stderr flood · deep recursion · tmpfs fill · network (IPv4, IPv6,
DNS, raw) · `/etc/shadow`, `/sf/*`, `/proc/1/environ`, `/proc/1/mem`,
`/proc/1/fd` · `/etc/passwd` is the image's and immutable · writes outside
scratch (8 paths) · symlink + hardlink tricks · compile-time `#include` of
staged files · compile bomb (`#include "/dev/zero"`) · signalling / ptracing
the supervisor, `unshare(CLONE_NEWUSER)`, `mount` · inherited-fd frame forgery
· forged frame in stdout · capability sets are empty, NNP=1, seccomp=2 ·
legitimate programs in all 4 languages still pass.

The session fixture asserts **no sandbox container survives the suite**, and
CI additionally checks `docker ps` for leftovers.

## gVisor (runsc)

`GVisorRunner` runs the same containers on gVisor's user-space kernel, so a
kernel bug reachable from user code hits the Sentry instead of the host
kernel. To enable it:

```bash
# on the worker host
curl -fsSL https://gvisor.dev/archive.key | sudo gpg --dearmor -o /usr/share/keyrings/gvisor.gpg
echo "deb [signed-by=/usr/share/keyrings/gvisor.gpg] https://storage.googleapis.com/gvisor/releases release main" \
  | sudo tee /etc/apt/sources.list.d/gvisor.list
sudo apt update && sudo apt install -y runsc
sudo runsc install            # registers the runtime in /etc/docker/daemon.json
sudo systemctl restart docker
# then
SF_RUNNER=gvisor docker compose up -d worker
```

Notes: gVisor applies its own syscall filter, so our seccomp profile is not
passed; gVisor's cgroupfs emulation may not expose `memory.peak` on every
release (memory then reads 0 and MLE relies on OOM events and runtime markers);
expect ~2x container start latency. Run the adversarial suite against it with
`SF_RUNNER=gvisor`. Other runners (nsjail, isolate) only need to implement
`Runner.execute` and speak the same frame protocol.

## Known limitations / further hardening

* The worker talks to the Docker daemon (socket = root-equivalent on that
  host). Run workers on **dedicated hosts** (see `DEPLOY.md`); consider
  rootless Docker or `userns-remap` so container root ≠ host root.
* Timing on shared hosts is noisy; time multipliers per language are generous.
* CPU time includes the JVM's JIT/GC threads (by design: it's what you pay).
