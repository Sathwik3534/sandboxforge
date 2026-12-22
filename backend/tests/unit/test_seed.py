"""Cross-check the trickier reference solutions against brute force on small random cases."""

from __future__ import annotations

import random
from itertools import combinations

from seed.problems import blast_radius, last_transmission, port_scan, zero_day


def _graph(rng: random.Random) -> tuple[int, list[tuple[int, int]]]:
    n = rng.randint(1, 7)
    return n, [(rng.randint(1, n), rng.randint(1, n)) for _ in range(rng.randint(0, 9))]


def _components(n: int, edges: list[tuple[int, int]]) -> int:
    group = list(range(n + 1))
    for u, v in edges:
        a, b = group[u], group[v]
        group = [a if g == b else g for g in group]
    return len(set(group[1:]))


def test_blast_radius() -> None:
    rng = random.Random(1)
    for _ in range(400):
        n, edges = _graph(rng)
        base = _components(n, edges)
        cuts = [i + 1 for i in range(len(edges)) if _components(n, edges[:i] + edges[i + 1 :]) > base]
        got = blast_radius(f"{n} {len(edges)}\n" + "\n".join(f"{u} {v}" for u, v in edges))
        assert list(map(int, got.split())) == [len(cuts), *cuts]


def test_zero_day() -> None:
    rng = random.Random(2)
    for _ in range(400):
        n, edges = _graph(rng)
        links = [(u, v, rng.randint(1, 9)) for u, v in edges]
        best = float("inf")
        for free in range(-1, len(links)):
            dist = [float("inf")] * (n + 1)
            dist[1] = 0
            for _ in range(n):
                for i, (u, v, c) in enumerate(links):
                    w = 0 if i == free else c
                    dist[v], dist[u] = min(dist[v], dist[u] + w), min(dist[u], dist[v] + w)
            best = min(best, dist[n])
        got = zero_day(f"{n} {len(links)}\n" + "\n".join(f"{u} {v} {c}" for u, v, c in links))
        assert int(got) == (-1 if best == float("inf") else best)


def test_last_transmission() -> None:
    rng = random.Random(3)
    for _ in range(200):
        files = [(rng.randint(1, 9), rng.randint(1, 20)) for _ in range(rng.randint(1, 8))]
        cap = rng.randint(1, 20)
        picks = (c for r in range(len(files) + 1) for c in combinations(files, r))
        best = max(sum(v for _, v in c) for c in picks if sum(s for s, _ in c) <= cap)
        assert (
            int(last_transmission(f"{len(files)} {cap}\n" + "\n".join(f"{s} {v}" for s, v in files))) == best
        )


def test_port_scan() -> None:
    rng = random.Random(4)
    for _ in range(300):
        w, k, t = rng.randint(1, 6), rng.randint(1, 3), 0
        rows: list[tuple[int, str, int]] = []
        flagged: list[str] = []
        for _ in range(rng.randint(1, 15)):
            t += rng.randint(0, 3)
            src = rng.choice("ab")
            rows.append((t, src, rng.randint(1, 4)))
            if src not in flagged and len({p for x, s, p in rows if s == src and x > t - w}) >= k:
                flagged.append(src)
        got = port_scan(f"{len(rows)} {w} {k}\n" + "\n".join(f"{a} {b} {c}" for a, b, c in rows))
        assert got.split() == (flagged or ["NONE"])
