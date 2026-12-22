"""End-to-end smoke test against a running stack (API + worker + sandbox).

    uv run --project backend python loadtest/smoke.py [--api http://localhost:8000]

Signs up a throwaway user, submits an accepted and a wrong solution, a
playground run, follows the SSE stream, and checks verdicts.
"""

from __future__ import annotations

import argparse
import json
import secrets
import sys
import time

import httpx

AC_SRC = 'n = int(input())\nbad = []\nfor i in range(1, n + 1):\n    data, check = input().split()\n    if sum(bytes.fromhex(data)) % 256 != int(check, 16):\n        bad.append(i)\nprint(*bad or ["CLEAN"])\n'
WA_SRC = "print('CLEAN')\n"
CPP_AC = """#include <bits/stdc++.h>
using namespace std;
int main(){int n,any=0;cin>>n;for(int i=1;i<=n;i++){string p,c;cin>>p>>c;int s=0;
for(size_t j=0;j<p.size();j+=2)s+=stoi(p.substr(j,2),0,16);if(s%256!=stoi(c,0,16)){cout<<i<<' ';any=1;}}if(!any)cout<<"CLEAN";}"""


class Session:
    def __init__(self, api: str) -> None:
        self.c = httpx.Client(base_url=api, timeout=30)

    def _h(self) -> dict[str, str]:
        return {"x-csrf-token": self.c.cookies.get("sf_csrf") or ""}

    def post(self, path: str, body: dict) -> httpx.Response:
        return self.c.post(path, json=body, headers=self._h())


def follow(s: Session, kind: str, job_id: str, timeout: float = 90) -> list[dict]:
    events: list[dict] = []
    with s.c.stream("GET", f"/{kind}/{job_id}/events", timeout=timeout) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if not line.startswith("data:"):
                continue
            ev = json.loads(line[5:].strip())
            events.append(ev)
            if ev["type"] in ("done", "error", "snapshot"):
                break
    return events


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8000")
    args = ap.parse_args()
    s = Session(args.api)
    name = "smoke_" + secrets.token_hex(4)
    r = s.post("/auth/signup", {"email": f"{name}@example.com", "username": name, "password": "smoke-test-pw-1"})
    assert r.status_code == 201, r.text
    print("signed up", name)

    failures = 0
    for label, lang, src, want in (("python AC", "python", AC_SRC, "AC"), ("python WA", "python", WA_SRC, "WA"),
                                   ("cpp AC", "cpp", CPP_AC, "AC")):
        t0 = time.time()
        r = s.post("/submissions", {"problem_slug": "bad-packets", "language": lang, "source": src})
        assert r.status_code == 202, r.text
        sid = r.json()["id"]
        events = follow(s, "submissions", sid)
        types = [e["type"] for e in events]
        final = events[-1]
        got = final.get("verdict") or final.get("submission", {}).get("verdict")
        ok = got == want
        failures += not ok
        chips = "".join("✓" if e.get("verdict") == "AC" else "✗" for e in events if e["type"] == "test_result")
        print(f"{'OK ' if ok else 'FAIL'} {label:<10} verdict={got} in {time.time() - t0:.1f}s  {chips}  {types[:4]}…")
        time.sleep(0.3)

    r = s.post("/playground", {"language": "javascript", "source": "console.log(require('fs').readFileSync(0,'utf8').toUpperCase())", "stdin": "hello sandbox"})
    assert r.status_code == 202, r.text
    events = follow(s, "playground", r.json()["id"])
    out = events[-1].get("result", {}).get("stdout", "").strip()
    ok = out == "HELLO SANDBOX"
    failures += not ok
    print(f"{'OK ' if ok else 'FAIL'} playground stdout={out!r}")

    lb = s.c.get("/leaderboard").json()
    print("leaderboard top:", lb[:3])
    print("FAILURES:", failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
