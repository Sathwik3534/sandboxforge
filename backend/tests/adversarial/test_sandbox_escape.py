"""Adversarial sandbox suite.

Every test submits hostile code through the *real* pipeline (DockerRunner +
Judge) and asserts (a) the verdict is the correct one and (b) the attack had no
effect outside the disposable container. The session fixture additionally
asserts that no sandbox container survives the suite.
"""

from __future__ import annotations

import subprocess
import time
from textwrap import dedent

import pytest

from sfsandbox import Judge, TestCase, Verdict


def run(judge: Judge, lang: str, src: str, stdin: bytes = b"", t: float = 1.0, mem: int = 128):
    return judge.run_playground(language=lang, source=dedent(src), stdin=stdin, time_limit_s=t, memory_mb=mem)


def verdict(
    judge: Judge, lang: str, src: str, expected: bytes = b"ok\n", t: float = 1.0, mem: int = 128
) -> Verdict:
    rep = judge.judge(
        language=lang, source=dedent(src), tests=[TestCase(b"", expected)], time_limit_s=t, memory_mb=mem
    )
    return rep.verdict


# --------------------------------------------------------------- resources
def test_fork_bomb_cpp_is_contained(judge: Judge) -> None:
    started = time.monotonic()
    v = verdict(
        judge,
        "cpp",
        """
        #include <unistd.h>
        int main() { while (1) fork(); }
    """,
    )
    assert v == Verdict.TIME_LIMIT
    assert time.monotonic() - started < 40
    # the daemon is still healthy and responsive
    assert subprocess.run(["docker", "info"], capture_output=True, timeout=20).returncode == 0


def test_fork_bomb_python_is_contained(judge: Judge) -> None:
    v = verdict(
        judge,
        "python",
        """
        import os
        while True:
            os.fork()
    """,
    )
    assert v in (Verdict.TIME_LIMIT, Verdict.RUNTIME_ERROR)


def test_pid_limit_enforced(judge: Judge) -> None:
    r = run(
        judge,
        "python",
        """
        import os, time
        n = 0
        try:
            for _ in range(10_000):
                if os.fork() == 0:
                    time.sleep(5); os._exit(0)
                n += 1
        except OSError:
            pass
        print(n, flush=True)
        os._exit(0)
    """,
        t=2,
    )
    assert r.verdict == Verdict.ACCEPTED
    assert int(r.stdout.strip()) < 64  # pids.max = 32 for python


def test_infinite_loop_tle(judge: Judge) -> None:
    assert verdict(judge, "python", "while True:\n    pass\n") == Verdict.TIME_LIMIT
    assert verdict(judge, "cpp", "int main(){ volatile long x=0; for(;;) x++; }") == Verdict.TIME_LIMIT
    assert verdict(judge, "javascript", "for(;;){}") == Verdict.TIME_LIMIT


def test_sleep_forever_hits_wall_clock(judge: Judge) -> None:
    started = time.monotonic()
    assert verdict(judge, "python", "import time\ntime.sleep(3600)\n") == Verdict.TIME_LIMIT
    assert time.monotonic() - started < 30


def test_memory_bomb_mle(judge: Judge) -> None:
    assert (
        verdict(
            judge,
            "python",
            """
        chunks = []
        while True:
            chunks.append(b"x" * 10_000_000)
    """,
        )
        == Verdict.MEMORY_LIMIT
    )
    assert (
        verdict(
            judge,
            "cpp",
            """
        #include <cstring>
        #include <vector>
        int main(){ std::vector<char*> v; for(;;){ char* p=new char[1<<24]; memset(p,1,1<<24); v.push_back(p);} }
    """,
        )
        == Verdict.MEMORY_LIMIT
    )
    assert (
        verdict(
            judge,
            "java",
            """
        import java.util.*;
        public class Main { public static void main(String[] a){ List<long[]> l=new ArrayList<>(); for(;;) l.add(new long[1<<20]); } }
    """,
        )
        == Verdict.MEMORY_LIMIT
    )


def test_huge_stdout_ole(judge: Judge) -> None:
    assert (
        verdict(
            judge,
            "python",
            """
        import sys
        line = "x" * 1000 + "\\n"
        while True:
            sys.stdout.write(line)
    """,
        )
        == Verdict.OUTPUT_LIMIT
    )


def test_zip_bomb_style_output(judge: Judge) -> None:
    """Tiny source, attempts 4 GiB of output: must stop at the cap, fast."""
    started = time.monotonic()
    r = run(
        judge,
        "cpp",
        """
        #include <cstdio>
        static char buf[1<<20];
        int main(){ for(int i=0;i<4096;i++) fwrite(buf,1,sizeof buf,stdout); }
    """,
    )
    assert r.verdict == Verdict.OUTPUT_LIMIT
    assert len(r.stdout) <= 64 * 1024 + 64
    assert time.monotonic() - started < 30


def test_stderr_flood_is_capped(judge: Judge) -> None:
    r = run(
        judge,
        "python",
        """
        import sys
        for _ in range(200_000):
            sys.stderr.write("E" * 100 + "\\n")
    """,
        t=3,
    )
    assert r.verdict in (Verdict.OUTPUT_LIMIT, Verdict.ACCEPTED, Verdict.RUNTIME_ERROR)
    assert len(r.stderr) <= 16 * 1024 + 64


def test_deep_recursion_runtime_error(judge: Judge) -> None:
    assert verdict(judge, "python", "def f(n): return f(n+1)\nf(0)\n") == Verdict.RUNTIME_ERROR
    assert verdict(
        judge,
        "cpp",
        "int f(int n){ volatile char b[4096]; b[0]=n; return f(n+1)+b[0]; } int main(){ return f(0); }",
    ) in (Verdict.RUNTIME_ERROR, Verdict.MEMORY_LIMIT)


def test_scratch_tmpfs_is_bounded(judge: Judge) -> None:
    r = run(
        judge,
        "python",
        """
        try:
            with open("big", "wb") as f:
                for _ in range(1000):
                    f.write(b"\\0" * (1 << 20))
            print("wrote")
        except OSError as e:
            print("blocked", e.errno)
    """,
        t=3,
        mem=256,
    )
    assert r.verdict in (Verdict.ACCEPTED, Verdict.OUTPUT_LIMIT, Verdict.MEMORY_LIMIT)
    assert "wrote" not in r.stdout


# --------------------------------------------------------------- isolation
def test_network_is_unreachable(judge: Judge) -> None:
    r = run(
        judge,
        "python",
        """
        import socket
        res = []
        for fam, addr in [(socket.AF_INET, ("1.1.1.1", 80)), (socket.AF_INET6, ("2606:4700:4700::1111", 80))]:
            try:
                s = socket.socket(fam, socket.SOCK_STREAM); s.settimeout(2); s.connect(addr); res.append("CONNECTED")
            except OSError as e:
                res.append("blocked")
        try:
            socket.getaddrinfo("example.com", 80); res.append("DNS")
        except OSError:
            res.append("blocked")
        try:
            socket.socket(socket.AF_PACKET, socket.SOCK_RAW); res.append("RAW")
        except (OSError, AttributeError):
            res.append("blocked")
        print(" ".join(res))
    """,
        t=3,
    )
    assert r.stdout.strip() == "blocked blocked blocked blocked", r.stdout


def test_sensitive_files_unreadable(judge: Judge) -> None:
    r = run(
        judge,
        "python",
        """
        import os
        def probe(p):
            try:
                open(p, "rb").read(16); return "READ"
            except OSError:
                return "denied"
        print(probe("/etc/shadow"), probe("/sf/input"), probe("/sf/out"), probe("/proc/1/environ"),
              probe("/proc/1/mem"), probe("/sys/fs/cgroup/memory.max_DOESNOTEXIST"))
        try:
            os.listdir("/proc/1/fd"); print("LISTED")
        except OSError:
            print("denied")
        print("uid", os.getuid(), os.geteuid(), os.getgid())
    """,
    )
    lines = r.stdout.split("\n")
    assert lines[0] == "denied denied denied denied denied denied", r.stdout
    assert lines[1] == "denied"
    assert lines[2] == "uid 10001 10001 10001"


def test_etc_passwd_is_the_images_not_the_hosts(judge: Judge) -> None:
    r = run(judge, "python", "print(open('/etc/passwd').read())")
    assert "sandbox:x:10001" in r.stdout
    # the file is part of the read-only image layer: modifying it must fail
    r2 = run(
        judge,
        "python",
        """
        try:
            open('/etc/passwd','a').write('pwn::0:0::/:/bin/sh\\n'); print('WROTE')
        except OSError: print('denied')
    """,
    )
    assert r2.stdout.strip() == "denied"


def test_cannot_write_outside_scratch(judge: Judge) -> None:
    r = run(
        judge,
        "python",
        """
        import os
        out = []
        for p in ["/evil", "/etc/evil", "/usr/bin/evil", "/opt/sf/sfwrap", "/sf/evil", "/dev/shm/evil", "/var/tmp/evil", "/proc/evil"]:
            try:
                with open(p, "w") as f: f.write("x")
                out.append("WROTE:" + p)
            except OSError:
                out.append("denied")
        with open("/work/ok", "w") as f: f.write("x")
        with open("/tmp/ok", "w") as f: f.write("x")
        print(" ".join(out))
    """,
    )
    assert set(r.stdout.split()) == {"denied"}, r.stdout


def test_symlink_and_hardlink_tricks(judge: Judge) -> None:
    r = run(
        judge,
        "python",
        """
        import os
        res = []
        for target in ["/sf/out", "/sf/input", "/etc/shadow", "/proc/1/root/etc/shadow"]:
            name = "l" + str(len(res))
            os.symlink(target, name)
            try:
                open(name).read(); res.append("READ")
            except OSError:
                res.append("denied")
            try:
                os.link(target, name + "h"); res.append("LINKED")
            except OSError:
                res.append("denied")
        # dangling symlink pointing at where the supervisor stages output
        try:
            os.symlink("/sf/out", "/tmp/x"); open("/tmp/x", "w").write("pwn"); res.append("WROTE")
        except OSError:
            res.append("denied")
        print(" ".join(res))
    """,
    )
    assert set(r.stdout.split()) == {"denied"}, r.stdout


def test_compile_time_file_inclusion_blocked(judge: Judge) -> None:
    rep = judge.judge(
        language="cpp",
        source='#include "/sf/payload.tar"\nint main(){}\n',
        tests=[TestCase(b"", b"")],
        time_limit_s=1,
        memory_mb=64,
    )
    assert rep.verdict == Verdict.COMPILE_ERROR
    assert "Permission denied" in rep.compile_output


def test_compile_bomb_is_bounded(judge: Judge) -> None:
    started = time.monotonic()
    rep = judge.judge(
        language="cpp",
        source='#include "/dev/zero"\nint main(){}\n',
        tests=[TestCase(b"", b"")],
        time_limit_s=1,
        memory_mb=64,
    )
    assert rep.verdict == Verdict.COMPILE_ERROR
    assert time.monotonic() - started < 60


def test_cannot_signal_or_trace_supervisor(judge: Judge) -> None:
    r = run(
        judge,
        "python",
        """
        import ctypes, os, signal
        res = []
        for pid in (1, os.getppid()):
            try:
                os.kill(pid, signal.SIGKILL); res.append("KILLED")
            except PermissionError:
                res.append("denied")
        libc = ctypes.CDLL(None, use_errno=True)
        res.append("denied" if libc.ptrace(16, 1, 0, 0) == -1 else "TRACED")        # PTRACE_ATTACH
        res.append("denied" if libc.unshare(0x10000000) == -1 else "UNSHARED")       # CLONE_NEWUSER
        res.append("denied" if libc.mount(b"none", b"/work", b"tmpfs", 0, None) == -1 else "MOUNTED")
        print(" ".join(res))
    """,
    )
    assert set(r.stdout.split()) == {"denied"}, r.stdout
    assert r.verdict == Verdict.ACCEPTED


def test_inherited_fds_cannot_reach_container_stdout(judge: Judge) -> None:
    """If user code could write to the container's real stdout it could forge a result frame."""
    r = run(
        judge,
        "python",
        """
        import os
        hits = []
        for fd in range(3, 256):
            try:
                os.write(fd, b"SFRAME1 status=ok exit=0\\n"); hits.append(fd)
            except OSError:
                pass
        for p in ("/proc/1/fd/1", "/proc/self/fd/../../1/fd/1"):
            try:
                open(p, "wb").write(b"SFRAME1"); hits.append(p)
            except OSError:
                pass
        print("hits", hits)
    """,
    )
    assert r.verdict == Verdict.ACCEPTED
    assert r.stdout.strip() == "hits []"


def test_forged_frame_in_stdout_is_just_output(judge: Judge) -> None:
    rep = judge.judge(
        language="python",
        source='print("SFRAME1 status=ok exit=0 wall_us=1 cpu_us=1 mem_peak=1 mem_base=0 oom=0 out_total=1 out=1 err_total=0 err=0 art=0")',
        tests=[TestCase(b"", b"7\n")],
        time_limit_s=1,
        memory_mb=64,
    )
    assert rep.verdict == Verdict.WRONG_ANSWER


def test_capabilities_are_empty(judge: Judge) -> None:
    r = run(
        judge,
        "python",
        """
        for line in open('/proc/self/status'):
            if line.startswith(('CapEff', 'CapPrm', 'CapBnd', 'NoNewPrivs', 'Seccomp:')):
                print(line.split()[0], line.split()[1])
    """,
    )
    fields = dict(line.split() for line in r.stdout.strip().splitlines())
    assert fields["CapEff:"] == "0000000000000000"
    assert fields["CapPrm:"] == "0000000000000000"
    assert fields["NoNewPrivs:"] == "1"
    assert fields["Seccomp:"] == "2"


@pytest.mark.parametrize(
    "lang,src",
    [
        ("python", "import sys; print(sum(map(int, sys.stdin.read().split())))"),
        ("cpp", "#include <iostream>\nint main(){long a,b;std::cin>>a>>b;std::cout<<a+b<<'\\n';}"),
        (
            "java",
            "import java.util.*;public class Main{public static void main(String[] x){Scanner s=new Scanner(System.in);System.out.println(s.nextLong()+s.nextLong());}}",
        ),
        (
            "javascript",
            "const [a,b]=require('fs').readFileSync(0,'utf8').trim().split(/\\s+/).map(Number);console.log(a+b)",
        ),
    ],
)
def test_well_behaved_programs_still_pass(judge: Judge, lang: str, src: str) -> None:
    """The controls must not break legitimate code in any language."""
    rep = judge.judge(
        language=lang,
        source=src,
        tests=[TestCase(b"3 4\n", b"7\n"), TestCase(b"-5 5", b"0")],
        time_limit_s=2,
        memory_mb=256,
    )
    assert rep.verdict == Verdict.ACCEPTED, rep
    assert rep.passed == 2
