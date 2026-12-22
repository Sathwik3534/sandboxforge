"""Seed missions (all original).

Each problem defines a reference ``solve(inp: str) -> str`` (the single source
of truth for expected outputs) and a deterministic ``gen(rng)`` producing the
hidden tests. ``scripts/verify_seed.py`` also runs every reference solution
through the real sandbox to prove the tests are consistent.
"""

from __future__ import annotations

import heapq
import random
from collections import Counter, deque
from collections.abc import Callable
from dataclasses import dataclass, field

Gen = Callable[[random.Random], list[str]]


@dataclass
class Spec:
    slug: str
    title: str
    difficulty: str
    tags: list[str]
    statement: str
    samples: list[tuple[str, str | None]]  # (input, explanation)
    gen: Gen
    solve: Callable[[str], str]
    time_limit_ms: int = 1000
    memory_limit_mb: int = 256
    checker: str = "whitespace"
    starter: dict[str, str] = field(default_factory=dict)


def ints(s: str) -> list[int]:
    return list(map(int, s.split()))


def arr(xs: list[int]) -> str:
    return " ".join(map(str, xs))


# Slugs of the classic problem set this one replaced; scripts/seed.py removes them.
RETIRED = [
    "two-sum",
    "valid-parentheses",
    "reverse-words",
    "climbing-stairs",
    "binary-search",
    "maximum-subarray",
    "merge-intervals",
    "longest-substring-without-repeating",
    "number-of-islands",
    "lru-cache",
    "coin-change",
    "top-k-frequent",
    "kth-largest",
    "product-except-self",
    "longest-increasing-subsequence",
    "trapping-rain-water",
    "edit-distance",
    "shortest-path",
    "median-two-sorted-arrays",
    "sliding-window-maximum",
]

WORDS = [
    "uplink",
    "ghost",
    "cipher",
    "relay",
    "static",
    "vault",
    "signal",
    "carbon",
    "mirror",
    "payload",
    "vector",
    "shadow",
    "kernel",
    "proxy",
    "ember",
]


def ip(rng: random.Random) -> str:
    return ".".join(str(rng.randint(1, 254)) for _ in range(4))


# ----------------------------------------------------------------- dead drop
def dead_drop(inp: str) -> str:
    key, msg = (bytes.fromhex(x) for x in inp.split())
    return bytes(b ^ key[i % len(key)] for i, b in enumerate(msg)).decode()


def dead_drop_gen(rng: random.Random) -> list[str]:
    out = []
    for klen, words in ((1, 1), (3, 4), (8, 20), (16, 500), (255, 5000), (7, 20_000), (4096, 20_000)):
        key = bytes(rng.randrange(256) for _ in range(klen))
        text = " ".join(rng.choice(WORDS) for _ in range(words)).encode()
        out.append(f"{key.hex()}\n{bytes(b ^ key[i % klen] for i, b in enumerate(text)).hex()}\n")
    return out


# ----------------------------------------------------------------- bad packets
def bad_packets(inp: str) -> str:
    t = inp.split()
    bad = [
        str(i // 2 + 1)
        for i in range(0, 2 * int(t[0]), 2)
        if sum(bytes.fromhex(t[i + 1])) % 256 != int(t[i + 2], 16)
    ]
    return " ".join(bad) or "CLEAN"


def bad_packets_gen(rng: random.Random) -> list[str]:
    out = []
    for n, size, rate in (
        (1, 1, 1.0),
        (5, 4, 0.0),
        (10, 8, 0.4),
        (1000, 32, 0.1),
        (5000, 100, 0.01),
        (50_000, 8, 0.3),
    ):
        lines = []
        for _ in range(n):
            data = bytes(rng.randrange(256) for _ in range(size))
            off = rng.randint(1, 255) if rng.random() < rate else 0
            lines.append(f"{data.hex()} {(sum(data) + off) % 256:02x}")
        out.append(f"{n}\n" + "\n".join(lines) + "\n")
    return out


# ----------------------------------------------------------------- lockout
def lockout(inp: str) -> str:
    t = inp.split()
    n, k = int(t[0]), int(t[1])
    streak: Counter[str] = Counter()
    locked: list[str] = []
    seen = set()
    for i in range(n):
        src, res = t[2 + 2 * i], t[3 + 2 * i]
        streak[src] = streak[src] + 1 if res == "FAIL" else 0
        if streak[src] >= k and src not in seen:
            seen.add(src)
            locked.append(src)
    return "\n".join(locked) or "NONE"


def lockout_gen(rng: random.Random) -> list[str]:
    out = []
    for n, k, hosts, p in (
        (1, 1, 1, 1.0),
        (10, 3, 2, 0.8),
        (1000, 5, 20, 0.6),
        (50_000, 8, 500, 0.5),
        (200_000, 12, 3000, 0.6),
        (1000, 1000, 5, 0.9),
    ):
        pool = [ip(rng) for _ in range(hosts)]
        rows = [f"{rng.choice(pool)} {'FAIL' if rng.random() < p else 'OK'}" for _ in range(n)]
        out.append(f"{n} {k}\n" + "\n".join(rows) + "\n")
    return out


# ----------------------------------------------------------------- bad free
def bad_free(inp: str) -> str:
    t = inp.split()
    live = set()
    for i in range(int(t[0])):
        op, block = t[1 + 2 * i], t[2 + 2 * i]
        if op == "alloc":
            live.add(block)
        elif block not in live:
            return f"BAD {op.upper()} {i + 1}"
        elif op == "free":
            live.remove(block)
    return f"LEAKS {len(live)}"


def bad_free_gen(rng: random.Random) -> list[str]:
    out = ["1\nfree 7\n", "3\nalloc 1\nfree 1\nuse 1\n"]
    for n, broken in ((20, False), (1000, True), (100_000, False), (200_000, True)):
        live: list[int] = []
        rows: list[str] = []
        fresh = 0
        for _ in range(n):
            roll = rng.random()
            if not live or roll < 0.4:
                fresh += 1
                live.append(fresh)
                rows.append(f"alloc {fresh}")
                continue
            j = rng.randrange(len(live))
            live[j], live[-1] = live[-1], live[j]
            rows.append(f"free {live.pop()}" if roll < 0.7 else f"use {live[-1]}")
        if broken:
            rows[-1] = f"{rng.choice(['use', 'free'])} {fresh + 1}"
        out.append(f"{n}\n" + "\n".join(rows) + "\n")
    return out


# ----------------------------------------------------------------- route table
def route_table(inp: str) -> str:
    def num(a: str) -> int:
        w, x, y, z = map(int, a.split("."))
        return w << 24 | x << 16 | y << 8 | z

    t = inp.split()
    n, q = int(t[0]), int(t[1])
    routes: dict[int, dict[int, str]] = {}
    for i in range(n):
        net, bits = t[2 + 2 * i].split("/")
        routes.setdefault(int(bits), {})[num(net) >> (32 - int(bits))] = t[3 + 2 * i]
    order = sorted(routes, reverse=True)
    out = []
    for a in t[2 + 2 * n : 2 + 2 * n + q]:
        v = num(a)
        out.append(next((routes[b][v >> (32 - b)] for b in order if v >> (32 - b) in routes[b]), "DROP"))
    return "\n".join(out)


def route_table_gen(rng: random.Random) -> list[str]:
    def dotted(v: int) -> str:
        return ".".join(str(v >> s & 255) for s in (24, 16, 8, 0))

    out = ["1 2\n0.0.0.0/0 gw\n1.2.3.4\n255.255.255.255\n"]
    for n, q in ((5, 10), (500, 1000), (20_000, 50_000), (50_000, 50_000)):
        rows = {}
        for i in range(n):
            bits = rng.randint(4, 32)
            rows[(rng.getrandbits(bits) << (32 - bits), bits)] = f"gw{i}"
        nets = list(rows)
        asks = []
        for _ in range(q):
            v, bits = rng.choice(nets)
            asks.append(
                dotted(
                    v | rng.getrandbits(32 - bits)
                    if bits < 32 and rng.random() < 0.7
                    else rng.getrandbits(32)
                )
            )
        table = "\n".join(f"{dotted(v)}/{b} {gw}" for (v, b), gw in rows.items())
        out.append(f"{len(rows)} {q}\n{table}\n" + "\n".join(asks) + "\n")
    return out


# ----------------------------------------------------------------- port scan
def port_scan(inp: str) -> str:
    t = inp.split()
    n, w, k = int(t[0]), int(t[1]), int(t[2])
    recent: dict[str, deque[tuple[int, str]]] = {}
    ports: dict[str, Counter[str]] = {}
    flagged: dict[str, None] = {}
    for i in range(n):
        ts, src, port = int(t[3 + 3 * i]), t[4 + 3 * i], t[5 + 3 * i]
        dq, cnt = recent.setdefault(src, deque()), ports.setdefault(src, Counter())
        dq.append((ts, port))
        cnt[port] += 1
        while dq[0][0] <= ts - w:
            _, old = dq.popleft()
            cnt[old] -= 1
            if not cnt[old]:
                del cnt[old]
        if len(cnt) >= k:
            flagged[src] = None
    return "\n".join(flagged) or "NONE"


def port_scan_gen(rng: random.Random) -> list[str]:
    out = []
    for n, w, k, hosts, nports in (
        (1, 1, 1, 1, 1),
        (20, 5, 3, 2, 6),
        (2000, 50, 6, 20, 40),
        (100_000, 5000, 30, 100, 60),
        (150_000, 100_000, 320, 200, 600),
        (100_000, 10**9, 780, 5, 800),
    ):
        pool = [ip(rng) for _ in range(hosts)]
        ts = 0
        rows = []
        for _ in range(n):
            ts += rng.randint(0, 2)
            rows.append(f"{ts} {rng.choice(pool)} {rng.randint(1, nports)}")
        out.append(f"{n} {w} {k}\n" + "\n".join(rows) + "\n")
    return out


# ----------------------------------------------------------------- reassembly
def reassembly(inp: str) -> str:
    t = inp.split()
    size, n = int(t[0]), int(t[1])
    buf = bytearray(size)
    for i in range(n):
        at, data = int(t[2 + 2 * i]), t[3 + 2 * i].encode()
        buf[at : at + len(data)] = data
    gap = buf.find(0)
    return buf.decode() if gap < 0 else f"GAP {gap}"


def reassembly_gen(rng: random.Random) -> list[str]:
    out = []
    for size, step, lost in (
        (1, 1, 0),
        (30, 5, 0),
        (30, 5, 1),
        (5000, 20, 0),
        (200_000, 40, 0),
        (200_000, 40, 3),
    ):
        text = "".join(rng.choice("abcdefghijklmnopqrstuvwxyz0123456789") for _ in range(size))
        parts = [(i, text[i : i + step + rng.randint(0, step)]) for i in range(0, size, step)]
        for _ in range(lost):
            del parts[(j := rng.randrange(1, len(parts) - 1)) - 1 : j + 1]
        parts += rng.sample(parts, len(parts) // 4)
        rng.shuffle(parts)
        out.append(f"{size} {len(parts)}\n" + "\n".join(f"{i} {d}" for i, d in parts) + "\n")
    return out


# ----------------------------------------------------------------- lateral movement
def lateral_movement(inp: str) -> str:
    t = ints(inp)
    n, m = t[0], t[1]
    adj: list[list[int]] = [[] for _ in range(n + 1)]
    for i in range(m):
        adj[t[2 + 2 * i]].append(t[3 + 2 * i])
    dist = {1: 0}
    dq = deque([1])
    while dq:
        u = dq.popleft()
        for v in adj[u]:
            if v not in dist:
                dist[v] = dist[u] + 1
                dq.append(v)
    return str(dist.get(n, "CONTAINED"))


def lateral_movement_gen(rng: random.Random) -> list[str]:
    out = ["1 0\n", "2 1\n2 1\n"]
    for n, m in ((10, 25), (1000, 2500), (100_000, 200_000)):
        rows = [f"{rng.randint(1, n)} {rng.randint(1, n)}" for _ in range(m - 4)]
        rows += [f"{rng.randint(1, n)} {n}" for _ in range(4)]
        out.append(f"{n} {m}\n" + "\n".join(rows) + "\n")
    chain = 100_000
    out.append(f"{chain} {chain - 1}\n" + "\n".join(f"{i} {i + 1}" for i in range(1, chain)) + "\n")
    return out


# ----------------------------------------------------------------- implant
def implant(inp: str) -> str:
    prog = [line.split() for line in inp.strip().split("\n")[1:]]
    reg = dict.fromkeys("ABCD", 0)
    out: list[str] = []
    pc = steps = 0
    while 0 <= pc < len(prog):
        if steps == 100_000:
            out.append("HUNG")
            break
        steps += 1
        op, r, *arg = prog[pc]
        pc += 1
        if op == "SET":
            reg[r] = int(arg[0])
        elif op == "ADD":
            reg[r] = (reg[r] + reg[arg[0]]) % 2**32
        elif op == "SUB":
            reg[r] = (reg[r] - reg[arg[0]]) % 2**32
        elif op == "OUT":
            out.append(str(reg[r]))
        elif reg[r]:
            pc += int(arg[0]) - 1
    return "\n".join(out) or "SILENT"


def implant_gen(rng: random.Random) -> list[str]:
    progs = [
        ["SET A 1"],
        ["SET A 0", "SET B 1", "SUB A B", "OUT A"],
        ["SET A 1", "JNZ A 0"],
        ["SET A 49998", "SET B 1", "SUB A B", "JNZ A -1", "OUT A"],
        ["SET A 30000", "SET B 1", "OUT A", "SUB A B", "JNZ A -2"],
        ["SET A 1", "SET B 40", "SET C 1", "ADD A A", "OUT A", "SUB B C", "JNZ B -3"],
    ]
    for n in (30, 200):
        prog = []
        for _ in range(n):
            r, s = rng.choice("ABCD"), rng.choice("ABCD")
            prog.append(
                rng.choice(
                    [
                        f"SET {r} {rng.randint(0, 99)}",
                        f"ADD {r} {s}",
                        f"SUB {r} {s}",
                        f"OUT {r}",
                        f"JNZ {r} {rng.randint(1, 6)}",
                    ]
                )
            )
        progs.append(prog)
    return [f"{len(p)}\n" + "\n".join(p) + "\n" for p in progs]


# ----------------------------------------------------------------- zero day
def zero_day(inp: str) -> str:
    t = ints(inp)
    n, m = t[0], t[1]
    adj: list[list[tuple[int, int]]] = [[] for _ in range(n + 1)]
    for i in range(m):
        u, v, c = t[2 + 3 * i : 5 + 3 * i]
        adj[u].append((v, c))
        adj[v].append((u, c))
    # state = node, or node + n + 1 once the exploit is spent
    off = n + 1
    best = [10**18] * (2 * off)
    best[1] = 0
    pq = [(0, 1)]
    while pq:
        d, s = heapq.heappop(pq)
        if d > best[s]:
            continue
        used = s >= off
        if s - off * used == n:
            return str(d)
        for v, c in adj[s - off * used]:
            for nd, ns in ((d + c, v + off * used),) if used else ((d + c, v), (d, v + off)):
                if nd < best[ns]:
                    best[ns] = nd
                    heapq.heappush(pq, (nd, ns))
    return "-1"


def zero_day_gen(rng: random.Random) -> list[str]:
    out = ["1 0\n", "2 1\n1 2 9\n", "3 1\n1 2 5\n"]
    for n, m in ((8, 14), (1000, 3000), (30_000, 60_000)):
        extra = m - (n - 1)
        rows = [(rng.randint(max(1, i - 50), i - 1), i) for i in range(2, n + 1)]
        rows += [(rng.randint(1, n), rng.randint(1, n)) for _ in range(extra)]
        rng.shuffle(rows)
        out.append(f"{n} {m}\n" + "\n".join(f"{u} {v} {rng.randint(1, 10**6)}" for u, v in rows) + "\n")
    return out


# ----------------------------------------------------------------- blast radius
def blast_radius(inp: str) -> str:
    t = ints(inp)
    n, m = t[0], t[1]
    adj: list[list[tuple[int, int]]] = [[] for _ in range(n + 1)]
    for i in range(m):
        u, v = t[2 + 2 * i], t[3 + 2 * i]
        adj[u].append((v, i + 1))
        adj[v].append((u, i + 1))
    seen = [0] * (n + 1)
    low = [0] * (n + 1)
    cuts = []
    clock = 0
    for root in range(1, n + 1):
        if seen[root]:
            continue
        clock += 1
        seen[root] = low[root] = clock
        stack = [(root, 0, iter(adj[root]))]
        while stack:
            u, via, it = stack[-1]
            for v, e in it:
                if e == via:
                    continue
                if seen[v]:
                    low[u] = min(low[u], seen[v])
                else:
                    clock += 1
                    seen[v] = low[v] = clock
                    stack.append((v, e, iter(adj[v])))
                    break
            else:
                stack.pop()
                if stack:
                    p = stack[-1][0]
                    low[p] = min(low[p], low[u])
                    if low[u] > seen[p]:
                        cuts.append(via)
    return f"{len(cuts)}\n{arr(sorted(cuts))}"


def blast_radius_gen(rng: random.Random) -> list[str]:
    out = ["2 1\n1 2\n", "2 2\n1 2\n2 1\n", "4 0\n"]
    for n, m in ((12, 14), (2000, 2300), (100_000, 120_000)):
        rows = [(rng.randint(max(1, i - 30), i - 1), i) for i in range(2, n + 1)]
        rows += [(rng.randint(1, n), rng.randint(1, n)) for _ in range(m - n + 1)]
        rng.shuffle(rows)
        out.append(f"{n} {m}\n" + "\n".join(f"{u} {v}" for u, v in rows) + "\n")
    chain = 100_000
    out.append(f"{chain} {chain - 1}\n" + "\n".join(f"{i} {i + 1}" for i in range(1, chain)) + "\n")
    return out


# ----------------------------------------------------------------- last transmission
def last_transmission(inp: str) -> str:
    t = ints(inp)
    n, cap = t[0], t[1]
    best = [0] * (cap + 1)
    for i in range(n):
        size, value = t[2 + 2 * i], t[3 + 2 * i]
        if size <= cap:
            best[size:] = [
                max(a, b + value) for a, b in zip(best[size:], best[: cap + 1 - size], strict=True)
            ]
    return str(best[cap])


def last_transmission_gen(rng: random.Random) -> list[str]:
    out = ["1 5\n6 100\n", "3 10\n5 10\n5 10\n6 19\n"]
    for n, cap in ((10, 50), (60, 5000), (100, 50_000), (100, 50_000)):
        rows = [f"{rng.randint(1, max(2, cap // 5))} {rng.randint(1, 10**6)}" for _ in range(n)]
        out.append(f"{n} {cap}\n" + "\n".join(rows) + "\n")
    return out


PROBLEMS: list[Spec] = [
    Spec(
        "dead-drop",
        "Dead Drop",
        "easy",
        ["crypto"],
        r"""
An agent left a message encrypted with a repeating XOR key. Byte $i$ of the message was XORed with
byte $i \bmod |key|$ of the key. You have both. Recover the text.

### Input
- Line 1: the key, as hex $(1 \le |key| \le 4096$ bytes$)$
- Line 2: the encrypted message, as hex $(1 \le |msg| \le 2 \cdot 10^5$ bytes$)$

### Output
The message. It contains only lowercase letters and single spaces.
""",
        [
            ("2a\n4d4245595e\n", "4d ^ 2a = 67, which is the letter `g`"),
            ("01ff\n6f90\n", "the key repeats every two bytes"),
        ],
        dead_drop_gen,
        dead_drop,
    ),
    Spec(
        "bad-packets",
        "Bad Packets",
        "easy",
        ["packets"],
        r"""
Someone is altering traffic in transit. Every packet carries a one-byte checksum: the sum of its payload
bytes, modulo 256. Find the packets whose checksum does not match.

### Input
- Line 1: $n$ $(1 \le n \le 5 \cdot 10^4)$
- Next $n$ lines: `payload checksum`, both hex. All payloads together are at most $5 \cdot 10^5$ bytes.

### Output
The positions of the altered packets, counted from 1, separated by spaces. Print `CLEAN` if there are none.
""",
        [("3\n0a0b 15\nffff fe\n0102 04\n", "01 + 02 = 03, but packet 3 claims 04"), ("1\n00 00\n", None)],
        bad_packets_gen,
        bad_packets,
    ),
    Spec(
        "lockout",
        "Lockout",
        "easy",
        ["logs"],
        r"""
You are watching a login server. Lock out an address the moment it fails $k$ times **in a row**. A successful
login from that address resets its streak. Attempts from other addresses do not matter.

### Input
- Line 1: $n$ $k$ $(1 \le k \le n \le 2 \cdot 10^5)$
- Next $n$ lines, in time order: `address OK` or `address FAIL`

### Output
Each locked address once, one per line, in the order they were locked. Print `NONE` if nobody was.
""",
        [
            (
                "6 2\n10.0.0.1 FAIL\n10.0.0.2 FAIL\n10.0.0.1 OK\n10.0.0.2 FAIL\n10.0.0.1 FAIL\n10.0.0.1 FAIL\n",
                "10.0.0.2 reaches two in a row first; 10.0.0.1 had its streak reset once",
            )
        ],
        lockout_gen,
        lockout,
    ),
    Spec(
        "bad-free",
        "Bad Free",
        "easy",
        ["memory"],
        r"""
You recovered the allocator log of a crashed implant. Find the first memory error in it.

- `alloc x` makes block $x$ live. The log never allocates a block that is already live.
- `use x` and `free x` are errors if $x$ is not live. `free x` ends its life.

### Input
$n$ $(1 \le n \le 2 \cdot 10^5)$, then $n$ operations, one per line.

### Output
`BAD USE i` or `BAD FREE i` for the first error, where $i$ is the line of the operation counted from 1.
If there is no error, print `LEAKS c`, where $c$ is the number of blocks still live.
""",
        [
            ("4\nalloc 1\nfree 1\nfree 1\nalloc 2\n", "operation 3 frees block 1 twice"),
            ("3\nalloc 1\nalloc 2\nfree 1\n", "block 2 was never freed"),
        ],
        bad_free_gen,
        bad_free,
    ),
    Spec(
        "route-table",
        "Route Table",
        "medium",
        ["network"],
        r"""
Rebuild a seized router. Each route is a network in CIDR form and a gateway. An address belongs to `a.b.c.d/p`
when their first $p$ bits are equal. If several routes match, the one with the **longest** prefix wins.

### Input
- Line 1: $n$ $q$ $(1 \le n, q \le 5 \cdot 10^4)$
- Next $n$ lines: `network/p gateway`, all networks distinct
- Next $q$ lines: an address to look up

### Output
For each address, its gateway, or `DROP` if no route matches.

> Checking every route for every address is $2.5 \cdot 10^9$ comparisons. There are only 33 prefix lengths.
""",
        [
            (
                "2 3\n10.0.0.0/8 core\n10.1.0.0/16 lab\n10.1.2.3\n10.9.9.9\n8.8.8.8\n",
                "10.1.2.3 matches both routes and /16 is longer",
            )
        ],
        route_table_gen,
        route_table,
        time_limit_ms=2000,
    ),
    Spec(
        "port-scan",
        "Port Scan",
        "medium",
        ["logs", "network"],
        r"""
A scanner gives itself away by touching many different ports in a short time. Flag a source as soon as the
connections it made in the last $w$ seconds hit at least $k$ **distinct** ports. For a connection at time $t$,
the last $w$ seconds are the times in $(t-w,\ t]$.

### Input
- Line 1: $n$ $w$ $k$ $(1 \le n \le 1.5 \cdot 10^5,\ 1 \le w \le 10^9)$
- Next $n$ lines: `time source port`, times never decrease

### Output
Each flagged source once, one per line, in the order they were flagged. Print `NONE` if there are none.
""",
        [
            (
                "5 10 3\n0 1.1.1.1 22\n4 1.1.1.1 80\n5 2.2.2.2 80\n9 1.1.1.1 443\n30 2.2.2.2 22\n",
                "1.1.1.1 touches 22, 80 and 443 within 10 seconds",
            ),
            (
                "3 5 2\n0 1.1.1.1 22\n5 1.1.1.1 80\n6 1.1.1.1 80\n",
                "at time 5 the connection at time 0 is already too old",
            ),
        ],
        port_scan_gen,
        port_scan,
        time_limit_ms=2000,
    ),
    Spec(
        "reassembly",
        "Reassembly",
        "medium",
        ["packets"],
        r"""
You captured a file as fragments: out of order, some repeated, some overlapping. Overlapping fragments always
agree. Put the file back together, or report where it first breaks.

### Input
- Line 1: the file length $L$ and the number of fragments $n$ $(1 \le L \le 2 \cdot 10^5)$
- Next $n$ lines: `offset data`, lowercase letters and digits, never past the end of the file.
  All data together is at most $10^6$ characters.

### Output
The file, or `GAP x` where $x$ is the smallest offset that no fragment covers.
""",
        [("8 3\n5 k01\n0 upl\n2 lin\n", None), ("6 2\n0 abc\n4 ef\n", "offset 3 is missing")],
        reassembly_gen,
        reassembly,
    ),
    Spec(
        "lateral-movement",
        "Lateral Movement",
        "medium",
        ["network", "graph"],
        r"""
Host 1 is compromised. If host $u$ trusts its session to host $v$, an intruder on $u$ can move to $v$ in one hop.
Trust is one-way. How many hops until they reach host $n$, the vault?

### Input
- Line 1: $n$ $m$ $(1 \le n \le 10^5,\ 0 \le m \le 2 \cdot 10^5)$
- Next $m$ lines: `u v`, the intruder can move from $u$ to $v$

### Output
The smallest number of hops, or `CONTAINED` if the vault cannot be reached.
""",
        [("4 4\n1 2\n2 3\n3 4\n2 4\n", "1, 2, 4"), ("3 2\n1 2\n3 2\n", "trust is one-way, so 3 is safe")],
        lateral_movement_gen,
        lateral_movement,
    ),
    Spec(
        "implant",
        "Implant",
        "medium",
        ["emulation"],
        r"""
You pulled bytecode off a device. Emulate it and record what it says. The chip has four 32-bit unsigned
registers `A B C D`, all starting at 0. Arithmetic wraps modulo $2^{32}$.

- `SET r v` puts the number $v$ in $r$
- `ADD r s` and `SUB r s` add or subtract register $s$ to or from $r$
- `OUT r` prints $r$
- `JNZ r k` moves $k$ instructions from here if $r$ is not 0 (`JNZ A -1` goes back one), otherwise continues

The program stops when it runs past either end. If it is still running after 100000 executed instructions, kill it.

### Input
$n$ $(1 \le n \le 1000)$, then $n$ instructions, one per line.

### Output
Every printed value on its own line, followed by `HUNG` if you had to kill it.
If there is nothing to print, print `SILENT`.
""",
        [
            ("5\nSET A 3\nSET B 1\nOUT A\nSUB A B\nJNZ A -2\n", "counts down from 3"),
            ("2\nSET A 1\nJNZ A 0\n", "jumps to itself forever"),
        ],
        implant_gen,
        implant,
        time_limit_ms=2000,
    ),
    Spec(
        "zero-day",
        "Zero Day",
        "hard",
        ["network", "graph"],
        r"""
Every link in this network costs time to break through. You also hold one zero-day: it opens a single link of your
choice for free, once. Links work in both directions. How fast can you get from host 1 to host $n$?

### Input
- Line 1: $n$ $m$ $(1 \le n \le 3 \cdot 10^4,\ 0 \le m \le 6 \cdot 10^4)$
- Next $m$ lines: `u v c` with $1 \le c \le 10^6$. Repeated links and links from a host to itself may appear.

### Output
The smallest total cost, or `-1` if host $n$ cannot be reached.

> The most expensive link on the cheapest path is not always the right one to skip.
""",
        [("4 4\n1 2 5\n2 4 5\n1 3 1\n3 4 100\n", "skip the link that costs 100: the total is 1")],
        zero_day_gen,
        zero_day,
        time_limit_ms=2000,
    ),
    Spec(
        "blast-radius",
        "Blast Radius",
        "hard",
        ["network", "graph"],
        r"""
Some cables are single points of failure: cut one and machines that could talk no longer can. Find them all before
someone else does.

### Input
- Line 1: $n$ $m$ $(1 \le n \le 10^5,\ 0 \le m \le 1.2 \cdot 10^5)$
- Next $m$ lines: `u v`, a cable between $u$ and $v$. Two machines may share several cables, and a cable may
  loop back to its own machine. The network may already be in pieces.

### Output
The number of critical cables, then on the next line their positions in the input, counted from 1, in increasing order.

> A chain of $10^5$ machines will overflow a recursive search.
""",
        [("4 4\n1 2\n2 3\n3 1\n3 4\n", "the first three cables form a loop, so only cable 4 is critical")],
        blast_radius_gen,
        blast_radius,
        time_limit_ms=2000,
    ),
    Spec(
        "last-transmission",
        "Last Transmission",
        "hard",
        ["dynamic-programming"],
        r"""
The relay is about to go dark and only $C$ megabytes will get through. Each file has a size and an intelligence
value, and half a file is worthless. Choose what to send.

### Input
- Line 1: $n$ $C$ $(1 \le n \le 100,\ 1 \le C \le 5 \cdot 10^4)$
- Next $n$ lines: `size value`, both at least 1 and at most $10^6$

### Output
The greatest total value you can send.
""",
        [("3 5\n2 3\n3 4\n4 5\n", "send the first two files")],
        last_transmission_gen,
        last_transmission,
        time_limit_ms=2000,
    ),
]
