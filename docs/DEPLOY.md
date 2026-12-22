# Deploying SandboxForge on a cheap VPS

Target: one small VPS for the web tier (Caddy + Next.js + API + Postgres +
Redis) and **one or more separate worker hosts** that run untrusted code. You
can start with everything on one box and split workers out later without
changing code.

```
                    ┌──────────── web host ────────────┐        ┌─── worker host(s) ───┐
 browser ──HTTPS──▶ │ Caddy ─┬─ /api/* ─▶ api :8000    │        │ worker ×N            │
                    │        └─ /*     ─▶ frontend     │        │   │ docker.sock      │
                    │ postgres :5432   redis :6379  ◀──┼─ WG ───┤   ▼                  │
                    └──────────────────────────────────┘ tunnel │ sandbox containers   │
                                                                 └──────────────────────┘
```

## 1. Web host (e.g. 2 vCPU / 4 GB)

```bash
# Ubuntu 24.04
curl -fsSL https://get.docker.com | sh
git clone https://github.com/<you>/sandboxforge && cd sandboxforge
cp .env.example .env
```

Edit `.env`:

```dotenv
SF_ENV=production
SF_JWT_SECRET=<python -c "import secrets;print(secrets.token_urlsafe(64))">
SF_FRONTEND_ORIGIN=https://judge.example.com
SF_COOKIE_SECURE=true
SF_COOKIE_PATH_PREFIX=/api
NEXT_PUBLIC_API_URL=/api
SF_ADMIN_PASSWORD=<strong password>
POSTGRES_PASSWORD=<strong password>
SF_DATABASE_URL=postgresql+asyncpg://sandboxforge:<pg password>@postgres:5432/sandboxforge
SF_DOMAIN=judge.example.com
ACME_EMAIL=you@example.com
GF_ADMIN_PASSWORD=<strong password>
```

Add a Caddy service with a `docker-compose.prod.yml` override:

```yaml
services:
  caddy:
    image: caddy:2.8-alpine
    ports: ["80:80", "443:443"]
    environment: { SF_DOMAIN: "${SF_DOMAIN}", ACME_EMAIL: "${ACME_EMAIL}" }
    volumes:
      - ./infra/caddy/Caddyfile:/etc/caddy/Caddyfile:ro
      - caddy_data:/data
    depends_on: [api, frontend]
  api:
    ports: !reset []                    # only reachable through Caddy...
    environment: { FORWARDED_ALLOW_IPS: "*" }  # ...so its X-Forwarded-For can be trusted
  frontend: { ports: !reset [] }
  worker:   { deploy: { replicas: 0 } } # workers live on worker hosts
volumes: { caddy_data: {} }
```

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
docker compose --profile observability up -d prometheus grafana   # optional, bound to 127.0.0.1
```

Point the DNS `A` record at the VPS; Caddy fetches a certificate on first
request. Grafana/Prometheus stay on `127.0.0.1` - reach them with
`ssh -L 3001:127.0.0.1:3001 web-host`.

## 2. Worker hosts (the dangerous part)

Workers need the database, Redis and a Docker daemon - nothing else. Treat
every worker host as **potentially compromised** (it runs hostile code):

* dedicated machine/VM, no other services, no SSH keys to anything else;
* only outbound connections to the web host's Redis/Postgres over a private
  link (WireGuard / provider VPC), never public ports;
* ideally rootless Docker or `userns-remap`, plus gVisor (`SF_RUNNER=gvisor`,
  see `SANDBOX.md`).

On the web host, expose Redis/Postgres only on the private interface, e.g.
`10.0.0.1` (WireGuard), by changing their `ports:` to `10.0.0.1:6379:6379` /
`10.0.0.1:5432:5432`, enable Redis `requirepass`, and use a separate Postgres
role for workers if you want least privilege (workers need `SELECT` on
problems/test_cases/users and `UPDATE` on submissions).

On each worker host:

```bash
curl -fsSL https://get.docker.com | sh
git clone https://github.com/<you>/sandboxforge && cd sandboxforge/backend
docker build -f Dockerfile.worker -t sandboxforge-worker .
docker run -d --name sf-worker --restart unless-stopped \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -e SF_JWT_SECRET=unused-by-worker-but-required-0123456789abcdef \
  -e SF_DATABASE_URL=postgresql+asyncpg://sandboxforge:<pw>@10.0.0.1:5432/sandboxforge \
  -e SF_REDIS_URL=redis://:<redis pw>@10.0.0.1:6379/0 \
  -e SF_WORKER_CONCURRENCY=4 -e SF_AUTO_BUILD_IMAGES=1 -e SF_ENV=production \
  -p 10.0.0.2:9100:9100 \
  sandboxforge-worker
```

Rule of thumb for `SF_WORKER_CONCURRENCY`: about one slot per 2 vCPUs (each
sandbox gets `--cpus 1`; compile steps get 2). Add hosts to scale; the Redis
consumer group distributes work, and a crashed worker's in-flight jobs are
reclaimed by the others after `SF_JOB_VISIBILITY_TIMEOUT_S`.

Add each worker's `10.0.0.x:9100` to `infra/prometheus/prometheus.yml` as a
static target (DNS discovery only works inside one compose project).

## 3. Operations

* **Backups:** `docker compose exec postgres pg_dump -U sandboxforge sandboxforge | gzip > backup.sql.gz` nightly.
  Redis holds only queue/cache state (leaderboard can be rebuilt from Postgres via Admin → Tools).
* **Upgrades:** `git pull && docker compose up -d --build` - the `migrate` service runs Alembic first.
* **Runner images:** rebuilt automatically by workers when missing; after
  changing `languages.yaml` run `python -m sfsandbox build-images` on each worker host.
* **Dead letters:** Admin → Queue shows the DLQ; rerun affected submissions from Admin → Tools.
* **Alerting ideas:** `sum(sf_queue_depth) > 200 for 5m`, `increase(sf_dead_letters_total[10m]) > 0`,
  p95 verdict latency > 30 s, worker utilization > 0.9 for 10 m (scale out).
