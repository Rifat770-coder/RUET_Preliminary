# Night Watch — Deterministic Stateful Fraud-Rule Engine

RUET CSE Fest 2K27 Byte City AI Hackathon — Mission 01: Night Watch.

## Endpoints
- `GET /health` → `200 {"status":"ok"}`
- `POST /decide` → Deterministic fraud decision / ACK / exact `400`, `409`, `422` error contract

## Quick Start (Local)
```powershell
.venv\Scripts\python.exe -m uvicorn nightwatch.app:app --app-dir src --host 0.0.0.0 --port 8000 --workers 1
```

## Run Tests
```powershell
.venv\Scripts\python.exe -m pytest -q
```

## Competition Tools
```powershell
# Replay Night 0 (concurrent OOO waves)
.venv\Scripts\python.exe tools\replay_night.py docs\Night_Watch_Night_0.json

# Inspect compiled AST & canonical hash
.venv\Scripts\python.exe tools\inspect_rules.py docs\Night_Watch_Night_0.json

# Inspect session timeline & balances
.venv\Scripts\python.exe tools\inspect_session.py docs\Night_Watch_Night_0.json

# Local load & latency benchmark (10 sessions x 30-request burst)
.venv\Scripts\python.exe tools\load_test.py --sessions 10 --burst 30
```

## Docker
```powershell
docker build -t nightwatch:latest .
docker run --rm -p 8000:8000 nightwatch:latest
```

> **Deployment note**: Always run with `--workers 1` so all requests for a `session_id` hit the same in-memory state.
