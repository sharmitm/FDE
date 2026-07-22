# Run & Deploy — Live Translate

Two services: the **Python AI service** (`:8000`, LLM + two-tier cache) and the
**Node gateway** (`:8787`, the only thing the browser talks to).

## Run locally

### 1. Python AI service
```bash
cd backend/ai-service-python
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then put your real ANTHROPIC_API_KEY in .env
uvicorn app:app --port 8000
```

### 2. Node gateway (separate terminal)
```bash
cd backend/gateway-node
npm install
cp .env.example .env          # PORT=8787, AI_SERVICE_URL=http://localhost:8000
npm start
```

### 3. Verify
```bash
curl -sf localhost:8000/health && curl -sf localhost:8787/health

# run twice — 2nd must be "cached": true with far lower latencyMs
curl -s localhost:8787/translate -H 'content-type: application/json' \
  -d '{"text":"Good morning","target":"es-MX"}'
curl -s localhost:8787/translate -H 'content-type: application/json' \
  -d '{"text":"Good morning","target":"es-MX"}'

# SLA gate (must exit 0)
python benchmark/bench.py
```

## Deployed instance

Both services run on Fly.io. The extension only needs the gateway URL.

| Service | URL |
| --- | --- |
| Gateway (browser-facing) | https://fde-live-translate-gateway-sharmitm.fly.dev |
| AI service | https://fde-live-translate-ai-sharmitm.fly.dev |
| Widget | https://fde-live-translate-gateway-sharmitm.fly.dev/widget.js |

Both apps run one `shared-cpu-1x` machine in `iad` with
`min_machines_running = 0` — they stop when idle and auto-start on the next
request, so expect a cold start of a few seconds on the first hit.

> **Trial expiry — the hosted URLs stop responding after 2026-07-29.**
> They run on a Fly.io free trial with no payment method attached. The captured
> evidence below is from the live deployment on 2026-07-22; after expiry, use
> the local instructions above, which exercise the identical code paths.

### Deployment evidence — captured 2026-07-22

Gateway health (gateway reports the AI service's health through itself, so this
one response proves both hops):
```
$ curl -s https://fde-live-translate-gateway-sharmitm.fly.dev/health
{"status":"ok","gatewayUptimeSec":52,
 "aiService":{"status":"ok","model":"claude-sonnet-5","cacheSize":1}}
```

Translation through the public gateway — real Claude call, then a cache hit:
```
$ curl -s https://…fly.dev/translate -d '{"text":"Good morning","target":"es-MX"}'
{"translated":"Buenos días","cached":false,"latencyMs":1504,"model":"claude-sonnet-5"}
{"translated":"Buenos días","cached":true,"latencyMs":0,"model":"claude-sonnet-5"}
```

Machines, both health checks passing:
```
$ fly status --app fde-live-translate-ai-sharmitm
 app │ 84ede7eb205568 │ iad │ started │ 1 total, 1 passing
$ fly status --app fde-live-translate-gateway-sharmitm
 app │ 287475e5b46dd8 │ iad │ started │ 1 total, 1 passing
```

Benchmark against the deployed gateway — full output in
[`benchmark/results/bench-deployed-2026-07-22.json`](benchmark/results/bench-deployed-2026-07-22.json):

| Metric | Deployed | SLA | |
| --- | --- | --- | --- |
| cache miss p95 | 2670 ms | ≤ 3500 ms | PASS |
| cache hit rate | 75.0 % | ≥ 60 % | PASS |
| error rate | 0.0 % (0/80) | ≤ 1 % | PASS |
| cache hit p95 | 863 ms | ≤ 60 ms | FAIL — see below |
| throughput | 12.8 req/s | ≥ 20 req/s | FAIL — see below |

**The two failures are measurement distance, not backend latency.** `sla.json`
targets `http://localhost:8787`, where round-trip time is ~0; this run crossed
the public internet to `iad`. Evidence: the service reports `latencyMs: 0` on
cache hits while the client waits ~250 ms, and `/health` — which does almost no
work — still costs 260–520 ms round trip, of which 180–360 ms is the TLS
handshake. A 60 ms cache-hit p95 is unreachable across a ~250 ms network floor.
Throughput follows from the same fact: concurrency 8 ÷ ~625 ms per request
≈ 13 req/s, with the machine never saturated. Run the gate locally for the
pass/fail decision; the numbers above are what a real user experiences.

## Deploy to Fly.io

Prereq: `flyctl` installed and `fly auth login`. Note that `fly auth login`
needs a real interactive terminal — it fails in non-TTY environments, where you
want `FLY_API_TOKEN` instead.

App names are globally unique across all of Fly, so substitute your own below.
`fly launch` is an interactive wizard; the non-interactive equivalent is
`fly apps create` + `fly deploy`, which is what these steps use.

### 1. Python AI service
```bash
cd backend/ai-service-python
fly apps create <ai-app> --org personal        # then set `app` in fly.toml to match
fly volumes create translations_data --size 1 --region iad --app <ai-app>   # SQLite persistence
echo 'ANTHROPIC_API_KEY=sk-ant-...' | fly secrets import --app <ai-app>     # avoids the key in shell history
fly deploy --remote-only
curl -sf https://<ai-app>.fly.dev/health
```

### 2. Node gateway (run from the assignment ROOT so the widget is bundled)
```bash
cd ../..                          # back to FDE/Assignment_1_Live_Translate
fly apps create <gateway-app> --org personal   # then set `app` in backend/gateway-node/fly.toml
```
Point the gateway at the deployed AI service by editing `AI_SERVICE_URL` under
`[env]` in `backend/gateway-node/fly.toml` (it is config, not a secret), then:
```bash
fly deploy --remote-only --config backend/gateway-node/fly.toml
fly scale count 1 --app <gateway-app>   # Fly adds a 2nd machine for HA on first deploy
curl -sf https://<gateway-app>.fly.dev/health
```

Do **not** pass `--dockerfile`: `[build] dockerfile` in `fly.toml` is resolved
relative to that file's own directory, so `fly.toml` already points at the
adjacent `Dockerfile` while the build context stays at the assignment root
(where `widget/` and the root `.dockerignore` live).

### 3. Point the extension at the deployed gateway
In the extension popup, set the backend URL to `https://<gateway-app>.fly.dev`,
then run the live-website test against a real site.

### Benchmark the deployed gateway
```bash
python benchmark/bench.py --target https://<gateway-app>.fly.dev
```
Cold starts count against the SLA, so warm the gateway with one `/health` call
before benchmarking.
