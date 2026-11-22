#!/bin/bash
# =============================================================================
# sfwrap - SandboxForge in-container supervisor shim.
#
# Trust model (see docs/SANDBOX.md):
#   * This script is baked into the runner image (read-only rootfs) and is the
#     ONLY thing that runs as uid 0 inside the container. The container holds
#     just CAP_SETUID, CAP_SETGID and CAP_KILL (everything else dropped) and
#     no-new-privileges, so "root" here cannot override file permissions,
#     mount, ptrace, load modules, use raw sockets, etc.
#   * Untrusted code ALWAYS runs as uid/gid 10001 via `setpriv`, so it can't
#     signal, ptrace or open /proc/<pid>/fd of this supervisor, and it cannot
#     read /sf (0700, owned by uid 0) where the frame data is staged.
#   * Before anything is written to the container's stdout, every remaining
#     process is SIGKILLed, so the result frame cannot be forged or raced.
#
# Usage:
#   sfwrap MODE CPU_S WALL_S OUT_CAP ERR_CAP FSIZE_KB STACK_KB ART_CAP ARTIFACTS -- CMD...
#     MODE       compile | run
#     ARTIFACTS  space separated globs (relative to /work) to export after a
#                successful compile, or "-" for none
#
# stdin  : trusted outer tar produced by the worker, containing
#            payload.tar  files for /work (may be attacker-produced; it is
#                         extracted *as the sandbox user*)
#            input        stdin for the program (optional)
# stdout : exactly one frame
#            SFRAME1 key=value ...\n<stdout bytes><stderr bytes><artifact tar>
# =============================================================================
set -u
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export LC_ALL=C.UTF-8
umask 077

if [ "$#" -lt 10 ]; then
  echo "SFRAME1 status=bad_args exit=0 wall_us=0 cpu_us=0 mem_peak=0 mem_base=0 oom=0 out_total=0 out=0 err_total=0 err=0 art=0"
  exit 0
fi

MODE=$1 CPU=$2 WALL=$3 OUTCAP=$4 ERRCAP=$5 FSIZE_KB=$6 STACK_KB=$7 ARTCAP=$8 ARTIFACTS=$9
shift 9
[ "${1:-}" = "--" ] && shift

SF=/sf
W=/work
CG=/sys/fs/cgroup
DROP=(setpriv --reuid=10001 --regid=10001 --clear-groups --inh-caps=-all --no-new-privs)

STATUS=ok EXIT=0 WALL_US=0 CPU_US=0 CPU0=0 MEM_PEAK=0 MEM_BASE=0 OOM=0 OOM0=0

# ---- fork-free helpers (must keep working even if pids.max is exhausted) ----
read_cpu() { # -> $REPLY (usage_usec)
  REPLY=0
  local k v
  while read -r k v; do
    if [ "$k" = usage_usec ]; then REPLY=$v; return; fi
  done < "$CG/cpu.stat"
}
read_oom() { # -> $REPLY (oom_kill events)
  REPLY=0
  local k v
  while read -r k v; do
    if [ "$k" = oom_kill ]; then REPLY=$v; return; fi
  done < "$CG/memory.events"
}
now_us() { REPLY=${EPOCHREALTIME/./}; }
nap() { read -r -t 0.01 -u 7 _ 2>/dev/null || true; }   # 10ms sleep, no fork

file_size() { # path -> $REPLY ; fork-free-ish (stat only once processes are dead)
  if [ -f "$1" ]; then REPLY=$(stat -c %s -- "$1"); else REPLY=0; fi
}

reap_all() {
  # kill(-1) from this uid-0 process reaches every process except PID 1 (tini,
  # which reaps zombies) and ourselves.
  local i n
  for ((i = 0; i < 400; i++)); do
    kill -9 -1 2>/dev/null
    read -r n < "$CG/pids.current" || n=0
    [ "$n" -le 2 ] && return
    nap
  done
}

emit() {
  local out_total err_total art=0 out err
  file_size "$SF/out"; out_total=$REPLY
  file_size "$SF/err"; err_total=$REPLY
  out=$(( out_total < OUTCAP ? out_total : OUTCAP ))
  err=$(( err_total < ERRCAP ? err_total : ERRCAP ))
  if [ "$STATUS" = ok ] && [ -f "$SF/art.tar" ]; then
    file_size "$SF/art.tar"; art=$REPLY
    if [ "$art" -gt "$ARTCAP" ]; then STATUS=artifact_too_large; art=0; fi
  fi
  printf 'SFRAME1 status=%s exit=%s wall_us=%s cpu_us=%s mem_peak=%s mem_base=%s oom=%s out_total=%s out=%s err_total=%s err=%s art=%s\n' \
    "$STATUS" "$EXIT" "$WALL_US" "$CPU_US" "$MEM_PEAK" "$MEM_BASE" "$OOM" "$out_total" "$out" "$err_total" "$err" "$art"
  [ "$out" -gt 0 ] && head -c "$out" -- "$SF/out"
  [ "$err" -gt 0 ] && head -c "$err" -- "$SF/err"
  [ "$art" -gt 0 ] && cat -- "$SF/art.tar"
  exit 0
}

# ---- 1. stage trusted inputs (as root, into 0700 /sf) ----------------------
chmod 0700 "$SF" 2>/dev/null
if ! tar -x -C "$SF" -f - --no-same-owner 2>/dev/null; then STATUS=setup_failed; emit; fi
mkfifo "$SF/.nap" && exec 7<>"$SF/.nap"
[ -f "$SF/input" ] || : > "$SF/input"
: > "$SF/out"; : > "$SF/err"

# ---- 2. unpack the (untrusted) payload as the sandbox user ------------------
if [ -f "$SF/payload.tar" ]; then
  if ! "${DROP[@]}" tar -x -C "$W" -f - --no-same-owner --no-same-permissions < "$SF/payload.tar" 2>/dev/null; then
    STATUS=setup_failed; emit
  fi
fi

# ---- 3. run the untrusted program -------------------------------------------
read_cpu; CPU0=$REPLY
read_oom; OOM0=$REPLY
read -r MEM_BASE < "$CG/memory.current" || MEM_BASE=0
CPU_HARD=$(( ${CPU%.*} + 1 ))
now_us; T0=$REPLY

(
  cd "$W" || exit 126
  ulimit -c 0
  ulimit -t "$CPU_HARD"
  ulimit -f "$FSIZE_KB"
  ulimit -s "$STACK_KB"
  ulimit -n 256
  echo 1000 > /proc/self/oom_score_adj 2>/dev/null   # OOM killer targets user code, not us
  exec 7<&- 3<&- 4<&- 5<&- 6<&- 8<&- 9<&-
  # `timeout` stays uid 0 (user code cannot kill it); setpriv drops to 10001.
  exec timeout -s KILL "$WALL" "${DROP[@]}" "$@"
) < "$SF/input" > "$SF/out" 2> "$SF/err"
EXIT=$?

now_us; T1=$REPLY
reap_all
WALL_US=$(( T1 - T0 ))
read_cpu; CPU_US=$(( REPLY - CPU0 ))
read_oom; OOM=$(( REPLY - OOM0 ))
read -r MEM_PEAK < "$CG/memory.peak" || MEM_PEAK=0

# ---- 4. export compile artifacts (packed as the sandbox user) ---------------
if [ "$MODE" = compile ] && [ "$EXIT" -eq 0 ] && [ "$ARTIFACTS" != "-" ]; then
  shopt -s nullglob
  cd "$W" || { STATUS=setup_failed; emit; }
  # shellcheck disable=SC2206  # intentional glob expansion of trusted patterns
  files=( $ARTIFACTS )
  cd / || true
  if [ "${#files[@]}" -eq 0 ]; then
    STATUS=no_artifacts
  elif ! "${DROP[@]}" tar -c -C "$W" -f - -- "${files[@]}" > "$SF/art.tar" 2>/dev/null; then
    STATUS=artifact_failed
  fi
  reap_all
fi

emit
