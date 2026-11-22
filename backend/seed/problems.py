"""Seed problem set.

Each problem defines a reference ``solve(inp: str) -> str`` (the single source
of truth for expected outputs) and a deterministic ``gen(rng)`` producing the
hidden tests. ``scripts/verify_seed.py`` also runs every reference solution
through the real sandbox to prove the tests are consistent.
"""

from __future__ import annotations

import heapq
import random
from collections import Counter, OrderedDict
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


# ----------------------------------------------------------------- two-sum
def two_sum(inp: str) -> str:
    t = ints(inp)
    n, nums, target = t[0], t[1 : 1 + t[0]], t[1 + t[0]]
    seen: dict[int, int] = {}
    for i, x in enumerate(nums):
        if target - x in seen:
            return f"{seen[target - x]} {i}"
        seen.setdefault(x, i)
    return "-1 -1"


def two_sum_gen(rng: random.Random) -> list[str]:
    out = []
    for n in (2, 3, 10, 1000, 50_000, 100_000, 100_000):
        while True:
            nums = rng.sample(range(-(10**9), 10**9), n)
            i, j = sorted(rng.sample(range(n), 2))
            target = nums[i] + nums[j]
            s = set(nums)
            if (
                sum(1 for k, x in enumerate(nums) if target - x in s and nums.index(target - x) != k) == 2
                or n > 1000
            ):
                break
        out.append(f"{n}\n{arr(nums)}\n{target}\n")
    return out


# ----------------------------------------------------------------- valid parentheses
def valid_parens(inp: str) -> str:
    s = inp.strip()
    pairs = {")": "(", "]": "[", "}": "{"}
    st: list[str] = []
    for c in s:
        if c in "([{":
            st.append(c)
        elif not st or st.pop() != pairs[c]:
            return "false"
    return "true" if not st else "false"


def valid_parens_gen(rng: random.Random) -> list[str]:
    def balanced(n: int) -> str:
        out, st = [], []
        for _ in range(n):
            if st and (rng.random() < 0.5 or len(st) > n // 4):
                out.append({"(": ")", "[": "]", "{": "}"}[st.pop()])
            else:
                c = rng.choice("([{")
                st.append(c)
                out.append(c)
        while st:
            out.append({"(": ")", "[": "]", "{": "}"}[st.pop()])
        return "".join(out)

    cases = ["()", "(]", "([)]", "{[]}", "((((", "]", balanced(10), balanced(1000), balanced(100_000)]
    b = list(balanced(100_000))
    b[rng.randrange(len(b))] = "("
    cases.append("".join(b))
    return [c + "\n" for c in cases]


# ----------------------------------------------------------------- max subarray
def max_subarray(inp: str) -> str:
    t = ints(inp)
    best, cur = -(10**18), 0
    for x in t[1 : 1 + t[0]]:
        cur = max(x, cur + x)
        best = max(best, cur)
    return str(best)


def max_subarray_gen(rng: random.Random) -> list[str]:
    out = []
    for n in (1, 5, 100, 10_000, 200_000, 200_000):
        xs = [rng.randint(-(10**4), 10**4) for _ in range(n)]
        out.append(f"{n}\n{arr(xs)}\n")
    out.append("4\n-5 -2 -9 -1\n")
    return out


# ----------------------------------------------------------------- climbing stairs
def climb(inp: str) -> str:
    n = int(inp)
    a, b = 1, 1
    for _ in range(n):
        a, b = b, a + b
    return str(a)


def climb_gen(rng: random.Random) -> list[str]:
    return [f"{n}\n" for n in (1, 2, 3, 10, 30, 45, 70, 90)]


# ----------------------------------------------------------------- binary search
def bsearch(inp: str) -> str:
    import bisect

    t = ints(inp)
    n = t[0]
    a = t[1 : 1 + n]
    q = t[1 + n]
    res = []
    for x in t[2 + n : 2 + n + q]:
        i = bisect.bisect_left(a, x)
        res.append(str(i if i < n and a[i] == x else -1))
    return "\n".join(res)


def bsearch_gen(rng: random.Random) -> list[str]:
    out = []
    for n, q in ((1, 3), (10, 10), (1000, 1000), (200_000, 200_000)):
        a = sorted(rng.sample(range(-(10**9), 10**9), n))
        qs = [rng.choice(a) if rng.random() < 0.5 else rng.randint(-(10**9), 10**9) for _ in range(q)]
        out.append(f"{n}\n{arr(a)}\n{q}\n{arr(qs)}\n")
    return out


# ----------------------------------------------------------------- merge intervals
def merge_intervals(inp: str) -> str:
    t = ints(inp)
    n = t[0]
    iv = sorted((t[1 + 2 * i], t[2 + 2 * i]) for i in range(n))
    out: list[list[int]] = []
    for s, e in iv:
        if out and s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return f"{len(out)}\n" + "\n".join(f"{s} {e}" for s, e in out)


def merge_intervals_gen(rng: random.Random) -> list[str]:
    out = []
    for n, span in ((1, 10), (5, 20), (100, 1000), (10_000, 10**6), (100_000, 10**9)):
        lines = []
        for _ in range(n):
            s = rng.randint(0, span)
            lines.append(f"{s} {s + rng.randint(0, max(1, span // max(1, n // 4)))}")
        out.append(f"{n}\n" + "\n".join(lines) + "\n")
    out.append("3\n1 4\n4 5\n6 6\n")
    return out


# ----------------------------------------------------------------- longest substring
def longest_substring(inp: str) -> str:
    s = inp.strip("\n")
    last: dict[str, int] = {}
    best = start = 0
    for i, c in enumerate(s):
        if c in last and last[c] >= start:
            start = last[c] + 1
        last[c] = i
        best = max(best, i - start + 1)
    return str(best)


def longest_substring_gen(rng: random.Random) -> list[str]:
    import string

    alpha = string.ascii_letters + string.digits
    cases = ["a", "bbbbb", "pwwkew", "abcdefghijklmnopqrstuvwxyz", "dvdf"]
    for n, k in ((1000, 5), (100_000, 26), (200_000, 62)):
        cases.append("".join(rng.choice(alpha[:k]) for _ in range(n)))
    return [c + "\n" for c in cases]


# ----------------------------------------------------------------- number of islands
def islands(inp: str) -> str:
    lines = inp.split()
    r, c = int(lines[0]), int(lines[1])
    g = [list(row) for row in lines[2 : 2 + r]]
    seen = [[False] * c for _ in range(r)]
    count = 0
    for i in range(r):
        for j in range(c):
            if g[i][j] == "1" and not seen[i][j]:
                count += 1
                stack = [(i, j)]
                seen[i][j] = True
                while stack:
                    x, y = stack.pop()
                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        a, b = x + dx, y + dy
                        if 0 <= a < r and 0 <= b < c and g[a][b] == "1" and not seen[a][b]:
                            seen[a][b] = True
                            stack.append((a, b))
    return str(count)


def islands_gen(rng: random.Random) -> list[str]:
    out = []
    for r, c, p in (
        (1, 1, 1.0),
        (3, 3, 0.5),
        (50, 50, 0.4),
        (500, 500, 0.45),
        (1000, 1000, 0.6),
        (1000, 1000, 0.3),
    ):
        rows = ["".join("1" if rng.random() < p else "0" for _ in range(c)) for _ in range(r)]
        out.append(f"{r} {c}\n" + "\n".join(rows) + "\n")
    # one giant snake-shaped island: punishes naive recursion depth
    r = c = 600
    rows = []
    for i in range(r):
        rows.append("1" * c if i % 2 == 0 else ("0" * (c - 1) + "1" if i % 4 == 1 else "1" + "0" * (c - 1)))
    out.append(f"{r} {c}\n" + "\n".join(rows) + "\n")
    return out


# ----------------------------------------------------------------- LRU cache
def lru(inp: str) -> str:
    toks = inp.split()
    cap, q = int(toks[0]), int(toks[1])
    i = 2
    cache: OrderedDict[int, int] = OrderedDict()
    out = []
    for _ in range(q):
        op = toks[i]
        if op == "get":
            k = int(toks[i + 1])
            i += 2
            if k in cache:
                cache.move_to_end(k)
                out.append(str(cache[k]))
            else:
                out.append("-1")
        else:
            k, v = int(toks[i + 1]), int(toks[i + 2])
            i += 3
            cache[k] = v
            cache.move_to_end(k)
            if len(cache) > cap:
                cache.popitem(last=False)
    return "\n".join(out)


def lru_gen(rng: random.Random) -> list[str]:
    out = []
    for cap, q, keys in (
        (1, 6, 3),
        (2, 20, 5),
        (50, 1000, 100),
        (1000, 200_000, 5000),
        (3000, 200_000, 4000),
    ):
        ops = []
        for _ in range(q):
            k = rng.randint(1, keys)
            if rng.random() < 0.5:
                ops.append(f"get {k}")
            else:
                ops.append(f"put {k} {rng.randint(0, 10**9)}")
        out.append(f"{cap} {q}\n" + "\n".join(ops) + "\n")
    return out


# ----------------------------------------------------------------- coin change
def coin_change(inp: str) -> str:
    t = ints(inp)
    n, coins, amount = t[0], t[1 : 1 + t[0]], t[1 + t[0]]
    inf = amount + 1
    dp = [0] + [inf] * amount
    for a in range(1, amount + 1):
        for c in coins:
            if c <= a and dp[a - c] + 1 < dp[a]:
                dp[a] = dp[a - c] + 1
    return str(dp[amount] if dp[amount] <= amount else -1)


def coin_change_gen(rng: random.Random) -> list[str]:
    out = ["1\n2\n3\n", "1\n1\n0\n", "3\n186 419 83\n6249\n"]
    for n, amt in ((5, 100), (10, 5000), (12, 10_000), (8, 10_000)):
        coins = rng.sample(range(2, 500), n)
        out.append(f"{n}\n{arr(coins)}\n{amt}\n")
    return out


# ----------------------------------------------------------------- LIS
def lis(inp: str) -> str:
    import bisect

    t = ints(inp)
    tails: list[int] = []
    for x in t[1 : 1 + t[0]]:
        i = bisect.bisect_left(tails, x)
        if i == len(tails):
            tails.append(x)
        else:
            tails[i] = x
    return str(len(tails))


def lis_gen(rng: random.Random) -> list[str]:
    out = []
    for n in (1, 8, 1000, 100_000, 200_000):
        out.append(f"{n}\n{arr([rng.randint(-(10**9), 10**9) for _ in range(n)])}\n")
    out.append(f"200000\n{arr(list(range(200_000)))}\n")
    return out


# ----------------------------------------------------------------- top k frequent
def top_k(inp: str) -> str:
    t = ints(inp)
    n, k = t[0], t[1]
    cnt = Counter(t[2 : 2 + n])
    best = sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))[:k]
    return arr([v for v, _ in best])


def top_k_gen(rng: random.Random) -> list[str]:
    out = []
    for n, k, vals in ((1, 1, 1), (6, 2, 3), (1000, 10, 50), (200_000, 100, 10_000), (200_000, 1, 2)):
        xs = [int(rng.paretovariate(1.2)) % vals for _ in range(n)]
        k = min(k, len(set(xs)))
        out.append(f"{n} {k}\n{arr(xs)}\n")
    return out


# ----------------------------------------------------------------- trapping rain water
def trap(inp: str) -> str:
    t = ints(inp)
    h = t[1 : 1 + t[0]]
    left, right = 0, len(h) - 1
    lmax = rmax = water = 0
    while left < right:
        if h[left] < h[right]:
            lmax = max(lmax, h[left])
            water += lmax - h[left]
            left += 1
        else:
            rmax = max(rmax, h[right])
            water += rmax - h[right]
            right -= 1
    return str(water)


def trap_gen(rng: random.Random) -> list[str]:
    out = ["1\n5\n", "3\n2 0 2\n"]
    for n in (100, 10_000, 200_000):
        out.append(f"{n}\n{arr([rng.randint(0, 10**5) for _ in range(n)])}\n")
    out.append(f"200000\n{arr([min(i, 200_000 - i) for i in range(200_000)])}\n")
    return out


# ----------------------------------------------------------------- edit distance
def edit_distance(inp: str) -> str:
    lines = inp.split("\n")
    a, b = lines[0].strip(), lines[1].strip() if len(lines) > 1 else ""
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] != b[j - 1]))
        prev = cur
    return str(prev[-1])


def edit_distance_gen(rng: random.Random) -> list[str]:
    out = ["horse\nros\n", "intention\nexecution\n", "a\na\n", "abc\n\n"]
    for n, m in ((50, 60), (500, 400), (2000, 2000)):
        a = "".join(rng.choice("acgt") for _ in range(n))
        b = "".join(rng.choice("acgt") for _ in range(m))
        out.append(f"{a}\n{b}\n")
    return out


# ----------------------------------------------------------------- dijkstra
def dijkstra(inp: str) -> str:
    t = ints(inp)
    n, m = t[0], t[1]
    adj: list[list[tuple[int, int]]] = [[] for _ in range(n + 1)]
    for i in range(m):
        u, v, w = t[2 + 3 * i], t[3 + 3 * i], t[4 + 3 * i]
        adj[u].append((v, w))
        adj[v].append((u, w))
    dist = [-1] * (n + 1)
    pq = [(0, 1)]
    best = [10**18] * (n + 1)
    best[1] = 0
    while pq:
        d, u = heapq.heappop(pq)
        if d > best[u]:
            continue
        for v, w in adj[u]:
            if d + w < best[v]:
                best[v] = d + w
                heapq.heappush(pq, (best[v], v))
    for i in range(1, n + 1):
        dist[i] = best[i] if best[i] < 10**18 else -1
    return arr(dist[1:])


def dijkstra_gen(rng: random.Random) -> list[str]:
    out = ["1 0\n", "3 1\n1 2 5\n"]
    for n, m in ((10, 20), (1000, 5000), (50_000, 150_000), (100_000, 200_000)):
        edges = [f"{rng.randint(1, n)} {rng.randint(1, n)} {rng.randint(1, 10**6)}" for _ in range(m)]
        out.append(f"{n} {m}\n" + "\n".join(edges) + "\n")
    return out


# ----------------------------------------------------------------- median of two sorted arrays
def median_two(inp: str) -> str:
    t = ints(inp)
    n = t[0]
    a = t[1 : 1 + n]
    m = t[1 + n]
    b = t[2 + n : 2 + n + m]
    merged = sorted(a + b)
    k = len(merged)
    med = merged[k // 2] if k % 2 else (merged[k // 2 - 1] + merged[k // 2]) / 2
    return f"{med:.5f}"


def median_two_gen(rng: random.Random) -> list[str]:
    out = ["1\n1\n1\n2\n", "0\n\n1\n7\n", "2\n1 3\n1\n2\n"]
    for n, m in ((10, 11), (1000, 0), (100_000, 100_001)):
        a = sorted(rng.randint(-(10**6), 10**6) for _ in range(n))
        b = sorted(rng.randint(-(10**6), 10**6) for _ in range(m))
        out.append(f"{n}\n{arr(a)}\n{m}\n{arr(b)}\n")
    return out


# ----------------------------------------------------------------- sliding window max
def window_max(inp: str) -> str:
    from collections import deque

    t = ints(inp)
    n, k = t[0], t[1]
    xs = t[2 : 2 + n]
    dq: deque[int] = deque()
    out = []
    for i, x in enumerate(xs):
        while dq and xs[dq[-1]] <= x:
            dq.pop()
        dq.append(i)
        if dq[0] <= i - k:
            dq.popleft()
        if i >= k - 1:
            out.append(xs[dq[0]])
    return arr(out)


def window_max_gen(rng: random.Random) -> list[str]:
    out = ["1 1\n5\n", "5 5\n1 2 3 4 5\n"]
    for n, k in ((100, 3), (100_000, 1000), (200_000, 100_000), (200_000, 2)):
        out.append(f"{n} {k}\n{arr([rng.randint(-(10**9), 10**9) for _ in range(n)])}\n")
    return out


# ----------------------------------------------------------------- reverse words
def reverse_words(inp: str) -> str:
    return " ".join(reversed(inp.split()))


def reverse_words_gen(rng: random.Random) -> list[str]:
    words = ["sandbox", "forge", "judge", "queue", "redis", "verdict", "kernel", "cgroup", "seccomp"]
    out = ["  hello   world  \n", "a\n"]
    for n in (10, 1000, 100_000):
        out.append(" ".join(rng.choice(words) for _ in range(n)) + "\n")
    return out


# ----------------------------------------------------------------- kth largest
def kth_largest(inp: str) -> str:
    t = ints(inp)
    n, k = t[0], t[1]
    return str(heapq.nlargest(k, t[2 : 2 + n])[-1])


def kth_largest_gen(rng: random.Random) -> list[str]:
    out = ["1 1\n42\n"]
    for n, k in ((10, 3), (1000, 1000), (200_000, 1), (200_000, 100_000)):
        out.append(f"{n} {k}\n{arr([rng.randint(-(10**9), 10**9) for _ in range(n)])}\n")
    return out


# ----------------------------------------------------------------- product except self
def product_except(inp: str) -> str:
    t = ints(inp)
    n, xs = t[0], t[1 : 1 + t[0]]
    mod = 10**9 + 7
    pre = [1] * (n + 1)
    for i, x in enumerate(xs):
        pre[i + 1] = pre[i] * x % mod
    out = [0] * n
    suf = 1
    for i in range(n - 1, -1, -1):
        out[i] = pre[i] * suf % mod
        suf = suf * xs[i] % mod
    return arr(out)


def product_except_gen(rng: random.Random) -> list[str]:
    out = ["2\n3 4\n", "4\n0 1 2 3\n"]
    for n in (10, 1000, 200_000):
        out.append(f"{n}\n{arr([rng.randint(0, 10**9) for _ in range(n)])}\n")
    return out


TWO_SUM_MD = r"""
Given an array of $n$ **distinct** integers `nums` and an integer `target`, return the
indices $i < j$ of the two numbers such that $\text{nums}_i + \text{nums}_j = \text{target}$.
Exactly one valid answer exists.

### Input
- Line 1: $n$ $(2 \le n \le 10^5)$
- Line 2: $n$ integers $\text{nums}_i$ $(|\text{nums}_i| \le 10^9)$
- Line 3: `target`

### Output
Print `i j` (0-based, $i < j$).

> An $O(n^2)$ scan will not pass the largest tests. Can you do it in $O(n)$?
"""

PROBLEMS: list[Spec] = [
    Spec(
        "two-sum",
        "Two Sum",
        "easy",
        ["array", "hash-table"],
        TWO_SUM_MD,
        [("4\n2 7 11 15\n9\n", "nums[0] + nums[1] = 2 + 7 = 9"), ("3\n3 2 4\n6\n", None)],
        two_sum_gen,
        two_sum,
    ),
    Spec(
        "valid-parentheses",
        "Valid Parentheses",
        "easy",
        ["stack", "string"],
        r"""
Given a string containing only the characters `()[]{}`, decide whether it is **valid**:
every opening bracket is closed by the same type of bracket, in the correct order.

### Input
A single line, the string $s$ $(1 \le |s| \le 2 \cdot 10^5)$.

### Output
`true` or `false`.
""",
        [("()[]{}\n", None), ("(]\n", "the `(` is closed by `]`")],
        valid_parens_gen,
        valid_parens,
    ),
    Spec(
        "reverse-words",
        "Reverse Words in a String",
        "easy",
        ["string"],
        r"""
Reverse the order of the words in a sentence. Words are separated by one or more spaces;
print them separated by exactly one space with no leading or trailing spaces.

### Input
One line of at most $10^6$ characters.

### Output
The words in reverse order.
""",
        [("the sky is blue\n", None), ("  hello world  \n", "extra spaces are dropped")],
        reverse_words_gen,
        reverse_words,
    ),
    Spec(
        "climbing-stairs",
        "Climbing Stairs",
        "easy",
        ["dynamic-programming", "math"],
        r"""
You are climbing a staircase with $n$ steps. Each move climbs either $1$ or $2$ steps.
In how many distinct ways can you reach the top?

The answer is $F_{n+1}$, the $(n+1)$-th Fibonacci number - it may exceed 64 bits for large $n$!

### Input
$n$ $(1 \le n \le 90)$

### Output
The number of ways.
""",
        [("2\n", "1+1 or 2"), ("3\n", "1+1+1, 1+2, 2+1")],
        climb_gen,
        climb,
    ),
    Spec(
        "binary-search",
        "Binary Search",
        "easy",
        ["array", "binary-search"],
        r"""
Given a sorted array of $n$ distinct integers and $q$ queries, print for each query the index of the
value in the array, or `-1` if it is absent.

### Input
- $n$, then $n$ sorted integers
- $q$, then $q$ query values $(1 \le n, q \le 2 \cdot 10^5)$

### Output
One line per query.
""",
        [("5\n-1 0 3 5 9\n2\n9 2\n", "9 is at index 4, 2 is absent")],
        bsearch_gen,
        bsearch,
    ),
    Spec(
        "maximum-subarray",
        "Maximum Subarray",
        "medium",
        ["array", "dynamic-programming"],
        r"""
Find the contiguous, non-empty subarray with the largest sum and print that sum.

### Input
$n$ $(1 \le n \le 2 \cdot 10^5)$ followed by $n$ integers in $[-10^4, 10^4]$.

### Output
The maximum subarray sum.
""",
        [("9\n-2 1 -3 4 -1 2 1 -5 4\n", "[4, -1, 2, 1] has sum 6")],
        max_subarray_gen,
        max_subarray,
    ),
    Spec(
        "merge-intervals",
        "Merge Intervals",
        "medium",
        ["array", "sorting"],
        r"""
Merge all overlapping intervals (intervals that touch, like $[1,4]$ and $[4,5]$, overlap).

### Input
$n$ $(1 \le n \le 10^5)$, then $n$ lines `start end` with $0 \le \text{start} \le \text{end} \le 2\cdot10^9$.

### Output
The number of merged intervals $k$, then $k$ lines `start end` sorted by start.
""",
        [("4\n1 3\n2 6\n8 10\n15 18\n", "[1,3] and [2,6] overlap into [1,6]")],
        merge_intervals_gen,
        merge_intervals,
    ),
    Spec(
        "longest-substring-without-repeating",
        "Longest Substring Without Repeating Characters",
        "medium",
        ["string", "sliding-window", "hash-table"],
        r"""
Given a string $s$, find the length of the longest substring without repeating characters.

### Input
One line, $0 \le |s| \le 2 \cdot 10^5$, letters and digits.

### Output
The length.
""",
        [("abcabcbb\n", "`abc`"), ("pwwkew\n", "`wke` - note `pwke` is a subsequence, not a substring")],
        longest_substring_gen,
        longest_substring,
    ),
    Spec(
        "number-of-islands",
        "Number of Islands",
        "medium",
        ["graph", "bfs", "dfs", "matrix"],
        r"""
Given an $r \times c$ grid of `1` (land) and `0` (water), count the islands. An island is a maximal group
of land cells connected horizontally or vertically.

### Input
`r c` $(1 \le r, c \le 1000)$, then $r$ lines of $c$ characters.

### Output
The number of islands.

> Watch out: a single snake-shaped island can be $\Theta(rc)$ cells long. Naive recursion will blow the stack.
""",
        [("4 5\n11000\n11000\n00100\n00011\n", None)],
        islands_gen,
        islands,
        time_limit_ms=2000,
    ),
    Spec(
        "lru-cache",
        "LRU Cache",
        "medium",
        ["design", "hash-table", "linked-list"],
        r"""
Simulate a **Least Recently Used** cache of capacity `cap`.

- `get k`: print the value of key `k` if present (this marks it as most recently used), else `-1`.
- `put k v`: insert or update `k`. If the cache exceeds `cap`, evict the least recently used key.

Both operations must run in $O(1)$ amortized time.

### Input
`cap q` $(1 \le \text{cap} \le 3000,\ 1 \le q \le 2\cdot10^5)$, then $q$ operations.

### Output
One line per `get`.
""",
        [
            (
                "2 9\nput 1 1\nput 2 2\nget 1\nput 3 3\nget 2\nput 4 4\nget 1\nget 3\nget 4\n",
                "`put 3` evicts key 2 (key 1 was used more recently)",
            )
        ],
        lru_gen,
        lru,
    ),
    Spec(
        "coin-change",
        "Coin Change",
        "medium",
        ["dynamic-programming"],
        r"""
Given coin denominations and an `amount`, print the fewest coins needed to make up exactly that amount,
or `-1` if impossible. You have infinitely many coins of each kind.

### Input
$n$ $(1 \le n \le 12)$, then $n$ coin values, then `amount` $(0 \le \text{amount} \le 10^4)$.

### Output
The minimum number of coins.
""",
        [("3\n1 2 5\n11\n", "5 + 5 + 1"), ("1\n2\n3\n", None)],
        coin_change_gen,
        coin_change,
        time_limit_ms=2000,
    ),
    Spec(
        "top-k-frequent",
        "Top K Frequent Elements",
        "medium",
        ["hash-table", "heap", "sorting"],
        r"""
Print the $k$ most frequent values, ordered by frequency (descending), breaking ties by value (ascending).

### Input
`n k`, then $n$ integers $(1 \le n \le 2\cdot10^5)$.

### Output
$k$ space-separated values.
""",
        [("6 2\n1 1 1 2 2 3\n", None)],
        top_k_gen,
        top_k,
    ),
    Spec(
        "kth-largest",
        "Kth Largest Element",
        "medium",
        ["heap", "quickselect"],
        r"""
Find the $k$-th largest element (not the $k$-th distinct!) in an unsorted array.

### Input
`n k` $(1 \le k \le n \le 2\cdot10^5)$, then $n$ integers.

### Output
The $k$-th largest value.
""",
        [("6 2\n3 2 1 5 6 4\n", None)],
        kth_largest_gen,
        kth_largest,
    ),
    Spec(
        "product-except-self",
        "Product of Array Except Self",
        "medium",
        ["array", "prefix-sum"],
        r"""
For each index $i$ print $\prod_{j \ne i} \text{nums}_j \bmod (10^9+7)$ **without using division**
(values may be zero).

### Input
$n$ $(2 \le n \le 2\cdot10^5)$, then $n$ integers in $[0, 10^9]$.

### Output
$n$ space-separated values.
""",
        [("4\n1 2 3 4\n", "24 = 2·3·4, 12 = 1·3·4, ...")],
        product_except_gen,
        product_except,
    ),
    Spec(
        "longest-increasing-subsequence",
        "Longest Increasing Subsequence",
        "hard",
        ["dynamic-programming", "binary-search"],
        r"""
Print the length of the longest **strictly** increasing subsequence.

### Input
$n$ $(1 \le n \le 2\cdot10^5)$, then $n$ integers.

### Output
The LIS length.

> The classic $O(n^2)$ DP times out. Aim for $O(n \log n)$ (patience sorting).
""",
        [("8\n10 9 2 5 3 7 101 18\n", "`2 3 7 101`")],
        lis_gen,
        lis,
    ),
    Spec(
        "trapping-rain-water",
        "Trapping Rain Water",
        "hard",
        ["two-pointers", "stack", "array"],
        r"""
Given $n$ non-negative bar heights (each bar has width 1), compute how much water is trapped after it rains.

### Input
$n$ $(1 \le n \le 2\cdot10^5)$, then $n$ heights in $[0, 10^5]$.

### Output
Total trapped water.
""",
        [("12\n0 1 0 2 1 0 1 3 2 1 2 1\n", None)],
        trap_gen,
        trap,
    ),
    Spec(
        "edit-distance",
        "Edit Distance",
        "hard",
        ["dynamic-programming", "string"],
        r"""
Print the minimum number of single-character insertions, deletions and substitutions that turn word
$a$ into word $b$ (Levenshtein distance).

$$
D_{i,j} = \min\bigl(D_{i-1,j}+1,\; D_{i,j-1}+1,\; D_{i-1,j-1} + [a_i \ne b_j]\bigr)
$$

### Input
Two lines, $a$ and $b$ $(0 \le |a|, |b| \le 2000)$.

### Output
The distance.
""",
        [("horse\nros\n", "horse → rorse → rose → ros")],
        edit_distance_gen,
        edit_distance,
        time_limit_ms=3000,
    ),
    Spec(
        "shortest-path",
        "Shortest Paths (Dijkstra)",
        "hard",
        ["graph", "shortest-path", "heap"],
        r"""
Given an undirected weighted graph with $n$ nodes and $m$ edges, print the shortest distance from node 1
to every node, or `-1` if unreachable.

### Input
`n m` $(1 \le n \le 10^5,\ 0 \le m \le 2\cdot10^5)$, then $m$ lines `u v w` with $1 \le w \le 10^6$.
Multi-edges and self-loops may appear.

### Output
$n$ space-separated distances.
""",
        [("4 4\n1 2 1\n2 3 2\n1 3 5\n3 4 1\n", "1→2→3 costs 3, cheaper than the direct edge")],
        dijkstra_gen,
        dijkstra,
        time_limit_ms=2000,
    ),
    Spec(
        "median-two-sorted-arrays",
        "Median of Two Sorted Arrays",
        "hard",
        ["binary-search", "divide-and-conquer"],
        r"""
Given two sorted arrays $A$ and $B$, print the median of the combined multiset. Answers within
$10^{-6}$ (absolute or relative) are accepted.

### Input
$n$, then $n$ sorted integers; $m$, then $m$ sorted integers. $n + m \ge 1$.

### Output
The median.
""",
        [("2\n1 3\n1\n2\n", "merged = [1,2,3]"), ("2\n1 2\n2\n3 4\n", "(2 + 3) / 2 = 2.5")],
        median_two_gen,
        median_two,
        checker="float",
    ),
    Spec(
        "sliding-window-maximum",
        "Sliding Window Maximum",
        "hard",
        ["deque", "sliding-window", "monotonic-queue"],
        r"""
For every window of size $k$ sliding over the array from left to right, print the maximum.

### Input
`n k` $(1 \le k \le n \le 2\cdot10^5)$, then $n$ integers.

### Output
$n - k + 1$ space-separated maxima.
""",
        [("8 3\n1 3 -1 -3 5 3 6 7\n", None)],
        window_max_gen,
        window_max,
    ),
]
