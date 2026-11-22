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

AC_SRC = "import sys\nt=list(map(int,sys.stdin.read().split()))\nn=t[0];a=t[1:1+n];g=t[1+n]\nseen={}\nfor i,x in enumerate(a):\n    if g-x in seen:\n        print(seen[g-x],i);break\n    seen.setdefault(x,i)\n"
WA_SRC = "print('0 1')\n"
CPP_AC = """#include <bits/stdc++.h>
using namespace std;
int main(){int n;cin>>n;vector<long long>a(n);for(auto&x:a)cin>>x;long long t;cin>>t;unordered_map<long long,int>m;
for(int i=0;i<n;i++){auto it=m.find(t-a[i]);if(it!=m.end()){printf("%d %d\\n",it->second,i);return 0;}m.emplace(a[i],i);}}"""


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
        r = s.post("/submissions", {"problem_slug": "two-sum", "language": lang, "source": src})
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
