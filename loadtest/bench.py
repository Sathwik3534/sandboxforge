"""End-to-end scaling benchmark: 1 -> N workers.

For each worker count it (re)scales the compose stack, fires a burst of
submissions through the public API (each a real compile + N sandboxed tests),
waits for every verdict and records:

* throughput  = completed submissions / wall time of the burst
* verdict latency p50/p95 = submit -> verdict observed by the client

    uv run --project backend python loadtest/bench.py --workers 1 2 3 4 --submissions 48

Results land in loadtest/results/bench.json and docs/benchmarks.svg.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import secrets
import statistics
import subprocess
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
COMPOSE = ["docker", "compose", "-f", str(ROOT / "docker-compose.yml"), "-f", str(ROOT / "docker-compose.bench.yml")]

# Accepted Python solution for dead-drop (2 samples + 7 hidden)
SOURCE = 'import sys\nkey, msg = (bytes.fromhex(x) for x in sys.stdin.read().split())\nprint(bytes(b ^ key[i % len(key)] for i, b in enumerate(msg)).decode())\n'
PROBLEM = "dead-drop"
TESTS = 9


def scale(n: int) -> None:
    subprocess.run([*COMPOSE, "up", "-d", "--no-build", "--scale", f"worker={n}", "api", "worker"],
                   check=True, capture_output=True)
    # wait until n workers are up and have registered with the consumer group
    for _ in range(60):
        out = subprocess.run([*COMPOSE, "ps", "worker", "--format", "{{.State}}"], capture_output=True, text=True).stdout
        if out.split().count("running") == n:
            break
        time.sleep(1)
    time.sleep(4)


async def signup(c: httpx.AsyncClient) -> dict[str, str]:
    name = "bench_" + secrets.token_hex(5)
    r = await c.post("/auth/signup", json={"email": f"{name}@example.com", "username": name, "password": "bench-password-1"})
    r.raise_for_status()
    return {"x-csrf-token": c.cookies.get("sf_csrf") or ""}


async def one(api: str, i: int, results: list[dict]) -> None:
    async with httpx.AsyncClient(base_url=api, timeout=120) as c:
        h = await signup(c)
        t0 = time.perf_counter()
        r = await c.post("/submissions", headers=h, json={
            "problem_slug": PROBLEM, "language": "python", "source": SOURCE + f"# {i} {secrets.token_hex(4)}\n"})
        r.raise_for_status()
        sid = r.json()["id"]
        while True:
            await asyncio.sleep(0.15)
            s = (await c.get(f"/submissions/{sid}")).json()
            if s["status"] in ("done", "failed"):
                results.append({"latency": time.perf_counter() - t0, "verdict": s["verdict"], "end": time.perf_counter()})
                return


async def burst(api: str, n: int) -> dict:
    results: list[dict] = []
    start = time.perf_counter()
    await asyncio.gather(*(one(api, i, results) for i in range(n)))
    wall = max(r["end"] for r in results) - start
    lat = sorted(r["latency"] for r in results)
    return {
        "submissions": n,
        "wall_s": round(wall, 2),
        "throughput_per_s": round(n / wall, 3),
        "tests_per_s": round(n * TESTS / wall, 2),
        "p50_s": round(statistics.median(lat), 2),
        "p95_s": round(lat[min(len(lat) - 1, int(0.95 * len(lat)))], 2),
        "accepted": sum(r["verdict"] == "AC" for r in results),
    }


def chart(rows: list[dict], path: Path) -> None:
    """Dependency-free SVG: throughput bars + p95 latency line."""
    w, h, pad = 640, 300, 50
    maxt = max(r["throughput_per_s"] for r in rows) * 1.2
    maxl = max(r["p95_s"] for r in rows) * 1.2
    bw = (w - 2 * pad) / len(rows)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" font-family="Inter,system-ui,sans-serif" font-size="12">',
             '<defs><linearGradient id="g" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#8b5cf6"/><stop offset="1" stop-color="#22d3ee"/></linearGradient></defs>',
             f'<rect width="{w}" height="{h}" rx="14" fill="#0c0c12"/>',
             f'<text x="{pad}" y="28" fill="#eeeef2" font-size="14" font-weight="600">Scaling 1 → {rows[-1]["workers"]} workers</text>',
             f'<text x="{w - pad}" y="28" fill="#a3a3b2" text-anchor="end">bars: submissions/s · line: p95 verdict latency (s)</text>']
    pts = []
    for i, r in enumerate(rows):
        x = pad + i * bw + bw * 0.2
        bh = (h - 2 * pad) * r["throughput_per_s"] / maxt
        y = h - pad - bh
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw * 0.6:.1f}" height="{bh:.1f}" rx="6" fill="url(#g)"/>')
        parts.append(f'<text x="{x + bw * 0.3:.1f}" y="{y - 6:.1f}" fill="#eeeef2" text-anchor="middle">{r["throughput_per_s"]}/s</text>')
        parts.append(f'<text x="{x + bw * 0.3:.1f}" y="{h - pad + 18}" fill="#a3a3b2" text-anchor="middle">{r["workers"]} worker{"s" if r["workers"] > 1 else ""}</text>')
        ly = h - pad - (h - 2 * pad) * r["p95_s"] / maxl
        pts.append((x + bw * 0.3, ly, r["p95_s"]))
    parts.append('<polyline fill="none" stroke="#fb7185" stroke-width="2.5" points="' + " ".join(f"{x:.1f},{y:.1f}" for x, y, _ in pts) + '"/>')
    for x, y, v in pts:
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="#fb7185"/><text x="{x + 8:.1f}" y="{y + 4:.1f}" fill="#fb7185">{v}s</text>')
    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--workers", type=int, nargs="+", default=[1, 2, 3, 4])
    ap.add_argument("--submissions", type=int, default=48)
    ap.add_argument("--merge", action="store_true", help="update rows in an existing bench.json instead of replacing it")
    args = ap.parse_args()
    out = ROOT / "loadtest" / "results"
    prior = json.loads((out / "bench.json").read_text()) if args.merge and (out / "bench.json").exists() else []
    rows = []
    for n in args.workers:
        print(f"scaling to {n} worker(s)…", flush=True)
        scale(n)
        asyncio.run(burst(args.api, 4))  # warm-up (image page cache, connection pools)
        res = {"workers": n, "slots": n * 2, **asyncio.run(burst(args.api, args.submissions))}
        rows.append(res)
        print(json.dumps(res), flush=True)
    by_workers = {r["workers"]: r for r in prior}
    by_workers.update({r["workers"]: r for r in rows})
    rows = [by_workers[k] for k in sorted(by_workers)]
    out.mkdir(exist_ok=True)
    (out / "bench.json").write_text(json.dumps(rows, indent=2))
    chart(rows, ROOT / "docs" / "benchmarks.svg")
    print("\n| workers | slots | submissions/s | tests/s | p50 latency | p95 latency | accepted |")
    print("|---|---|---|---|---|---|---|")
    for r in rows:
        print(f"| {r['workers']} | {r['slots']} | {r['throughput_per_s']} | {r['tests_per_s']} | {r['p50_s']} s | {r['p95_s']} s | {r['accepted']}/{r['submissions']} |")


if __name__ == "__main__":
    main()
