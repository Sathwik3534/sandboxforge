// k6 API load test: browse + sample runs with a realistic mix.
//   docker run --rm -i --add-host=host.docker.internal:host-gateway \
//     -e API=http://host.docker.internal:8000 grafana/k6:0.57.0 run - < loadtest/k6/api-load.js
// Run with docker-compose.bench.yml so abuse limits don't throttle the test.
import http from "k6/http";
import { check, sleep } from "k6";
import { Trend, Rate } from "k6/metrics";

const API = __ENV.API || "http://localhost:8000";
const verdictLatency = new Trend("verdict_latency_ms", true);
const accepted = new Rate("accepted");

export const options = {
  scenarios: {
    browse: { executor: "constant-vus", vus: 20, duration: "1m", exec: "browse" },
    judge: { executor: "ramping-vus", startVUs: 1, stages: [{ duration: "20s", target: 8 }, { duration: "40s", target: 8 }], exec: "judge" },
  },
  thresholds: {
    "http_req_duration{scenario:browse}": ["p(95)<250"],
    http_req_failed: ["rate<0.01"],
    accepted: ["rate>0.99"],
  },
};

function login() {
  const name = `k6_${__VU}_${Date.now().toString(36)}`;
  const r = http.post(`${API}/auth/signup`, JSON.stringify({ email: `${name}@example.com`, username: name, password: "k6-password-123" }), {
    headers: { "content-type": "application/json" },
  });
  check(r, { "signed up": (res) => res.status === 201 });
  const jar = http.cookieJar();
  return jar.cookiesForURL(API).sf_csrf[0];
}

export function browse() {
  check(http.get(`${API}/problems`), { "problems 200": (r) => r.status === 200 });
  check(http.get(`${API}/problems/bad-packets`), { "problem 200": (r) => r.status === 200 });
  check(http.get(`${API}/leaderboard`), { "leaderboard 200": (r) => r.status === 200 });
  sleep(0.5);
}

let csrf = null;
export function judge() {
  if (!csrf) csrf = login();
  const src = `import sys\nkey, msg = (bytes.fromhex(x) for x in sys.stdin.read().split())\nprint(bytes(b ^ key[i % len(key)] for i, b in enumerate(msg)).decode())\n# ${__VU}-${__ITER}-${Math.random()}`;
  const t0 = Date.now();
  const r = http.post(`${API}/submissions`, JSON.stringify({ problem_slug: "dead-drop", language: "python", source: src, kind: "run" }), {
    headers: { "content-type": "application/json", "x-csrf-token": csrf },
  });
  if (!check(r, { "submitted 202": (res) => res.status === 202 })) return;
  const id = r.json("id");
  for (let i = 0; i < 300; i++) {
    sleep(0.2);
    const s = http.get(`${API}/submissions/${id}`, { tags: { name: "poll" } });
    const status = s.json("status");
    if (status === "done" || status === "failed") {
      verdictLatency.add(Date.now() - t0);
      accepted.add(s.json("verdict") === "AC");
      return;
    }
  }
}
