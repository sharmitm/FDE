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

## Deploy to Fly.io

Prereq: `flyctl` installed and `fly auth login` (or `FLY_API_TOKEN` set).

### 1. Python AI service
```bash
cd backend/ai-service-python
fly launch --no-deploy            # pick a unique app name; keep the generated fly.toml settings
fly volumes create translations_data --size 1 --region iad   # SQLite persistence
fly secrets set ANTHROPIC_API_KEY=sk-ant-...
fly deploy
fly status                        # note the public URL: https://<ai-app>.fly.dev
curl -sf https://<ai-app>.fly.dev/health
```

### 2. Node gateway (run from the assignment ROOT so the widget is bundled)
```bash
cd ../..                          # back to FDE/Assignment_1_Live_Translate
fly launch --no-deploy --config backend/gateway-node/fly.toml \
           --dockerfile backend/gateway-node/Dockerfile
fly secrets set AI_SERVICE_URL=https://<ai-app>.fly.dev \
           --config backend/gateway-node/fly.toml
fly deploy --config backend/gateway-node/fly.toml \
           --dockerfile backend/gateway-node/Dockerfile
curl -sf https://<gateway-app>.fly.dev/health
```

### 3. Point the extension at the deployed gateway
In the extension popup, set the backend URL to `https://<gateway-app>.fly.dev`,
then run the live-website test against a real site.

### Benchmark the deployed gateway
```bash
python benchmark/bench.py --target https://<gateway-app>.fly.dev
```
