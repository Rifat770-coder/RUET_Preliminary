# Night Watch — Deterministic Stateful Fraud-Rule Engine & Operations Dashboard

**RUET CSE Fest 2K27 · Byte City AI Hackathon · Mission 01: Night Watch**

Night Watch is a deterministic, stateful banking fraud-rule engine exposed as an HTTP API (`GET /health`, `POST /decide`) with a companion React/TypeScript operations dashboard for monitoring, auditing, and replaying simulated banking nights.

> **Runtime Guarantee:** Zero LLM calls in the production request path. Every natural-language rule from `SESSION_START` and `RULES_UPDATE` is compiled deterministically into a canonical AST and evaluated with strict JSON type semantics.

---

## Key Capabilities

### Backend (`src/nightwatch/`)
- **API Contract:** Exposes `GET /health` (`200 {"status":"ok"}`) and `POST /decide` (raw-body parsing so FastAPI's default 422 shape never leaks out).
- **Exact Error Codes (all 9):** `400` (`MALFORMED_JSON`, `MISSING_FIELD`, `INVALID_FIELD`, `UNKNOWN_TYPE`, `UNKNOWN_SESSION`, `UNKNOWN_ACCOUNT`), `409` (`PAYLOAD_MISMATCH`, `STALE_SEQ`), `422` (`COMPILATION_FAILED`). Invalid `400` events never mutate state or consume a `seq`; `422` consumes its `seq`, caches the response, and preserves the prior ruleset (or empty ruleset with defaults on `SESSION_START`).
- **All 15 Official Event Types:** `SESSION_START`, `SESSION_END`, `RULES_UPDATE`, `SALARY_CREDIT`, `REMITTANCE_IN`, `TRANSFER`, `MFS_CASHOUT`, `CARD_TXN`, `BILL_PAY`, `LOGIN`, `DEVICE_CHANGE`, `SIM_SWAP`, `PASSWORD_RESET`, `BENEFICIARY_ADD`, `ANALYST_VERDICT`.
- **Per-Session Ordering & Concurrency:**
  - Strict session isolation (`SessionRegistry` + per-session `RLock` + `Sequencer`).
  - Logical ordering strictly by `seq` (`received_at` is ignored by all logic and excluded from canonical payload hashing).
  - Duplicate handling (both processed and concurrently buffered) returns exact immutable first-response bytes without reprocessing.
  - Non-blocking out-of-order `asyncio.Future` buffering with bounded `gap_timeout_ms` (multi-slot gaps do not multiply wait time) and `409 STALE_SEQ` for late dropped events.
- **Bank Mechanics & Atomic Ledger:**
  - All-or-nothing `Plan` / `apply_plan` state transitions.
  - 7-step decision pipeline: money-in credit (even into frozen accounts) → frozen account (`ACCOUNT_FROZEN`) → funds check (`INSUFFICIENT_FUNDS`) → rule evaluation → per-Dhaka-hour hold capacity (`HOLD_CAPACITY_EXCEEDED`, never refunded) → permanent `FREEZE` → apply & store.
  - `INTERNAL` transfers credit receivers atomically on `APPROVE` or on `ANALYST_VERDICT LEGIT` of an open `HOLD`.
  - `ANALYST_VERDICT` resolves open holds once (`FRAUD` releases, `LEGIT` captures) and marks `counterparty.confirmed_fraud` on any `FRAUD` verdict for a processed `TRANSFER`.
- **Data-Driven Feature Engine:**
  - `seq`-ordered `EventHistory` with per-`(key_kind, type, value)` and per-`event_type` `bisect` window indices.
  - All **49 official `f.*` features**, **8 built-in facts**, and **36 `event.*` fields** with exact `[t - W, t]` inclusive `event.ts` windows, include/exclude current-event qualification, and strict type/missing-key semantics.
- **Staged Deterministic English Rule Compiler:**
  - 7-stage pipeline: NFC normalization + quoted-literal masking → outcome/reason/freeze/stop extraction (condition-first & outcome-first) → recursive-descent grouping (`All`, `Any_`, `Not`, empty groups) → Keyword Table phrase resolver (unknown facts compile to missing, never 422) → AST validation (nesting ≤ 5) → canonical AST hashing → thread-safe ruleset cache.
  - Strict evaluator (`bool` is never an `int`, Unicode NFC + lowercase `contains_any`, exact missing/`null` semantics, priority + code-point `id` tie-breaking, `stop` flag).
- **Observability & Persistence Abstraction:** Structured JSON logs (`session_id`, `seq`, `type`, `ruleset_version`, `decision`, `balance_after`, `latency_ms`), thread-safe `Metrics`, and `SessionStore` protocol.

### Frontend Operations Dashboard (`frontend/`)
- **Stack:** React 18, TypeScript, Vite, React Router v6, TanStack Query v5, Lucide Icons, Vitest + React Testing Library.
- **6 Primary Destinations + Diagnostics:**
  1. **Command center** — Health, p50/p95/p99 latency trend chart, decision distribution, actionable "What needs attention" links, recent activity table.
  2. **Sessions & Session workspace** — Filterable nights table with per-session drill-down.
  3. **Event stream** — Filterable table with OOO/duplicate/stale/422/HOLD/DECLINE/FREEZE markers and an accessible 6-tab right-side `EventDetailDrawer`.
  4. **Rules and compiler** — Active ruleset metadata, `facts_read` panel, split English-text / canonical AST tree view.
  5. **Ledger and holds** — Account table with explicit balance conservation verification (`Opening + Credits − Debits − Reserved = Available`), hold lifecycle & analyst verdicts, ledger timeline.
  6. **Replay lab** — Built-in Night 0 (`P-03`) + JSON upload, delivery vs logical `seq` timelines, step/run/pause against live `POST /decide`, field-level actual-vs-expected diff viewer, JSON report export, and gated local-only adversarial scenario runner.
  7. **Diagnostics** — Latency histogram, status/error distributions, ordering rates, slowest requests, and redacted structured logs.
- **Strict Honesty:** Explicitly separates `Demo data` mode from `Live API` mode and never silently substitutes mock data on backend errors.

---

## Project Structure

```text
RUET_Preliminary/
├── docs/                           # Official specification PDFs, Night 0 JSON, architecture design
├── src/nightwatch/
│   ├── app.py                      # FastAPI app (/health, /decide) & JSON error handlers
│   ├── engine.py                   # Core orchestrator, structured logging, metrics
│   ├── errors.py                   # Exact 400/409/422 ApiError & CompilationError definitions
│   ├── validation/                 # Strict JSON parser, declarative 15-type schema, canonical hash
│   ├── model/                      # Strict Pydantic event models & compiled rule AST dataclasses
│   ├── session/                    # Session container, SessionRegistry, OOO Sequencer
│   ├── bank/                       # Atomic ledger, 7-step decision pipeline, analyst verdicts
│   ├── history/                    # Seq-ordered EventHistory with bisect window indices
│   ├── features/                   # 49-feature registry, generic calculator, 8 built-in facts
│   ├── rules/                      # 7-stage English compiler, cache, strict AST evaluator
│   ├── obs/                        # Thread-safe latency/decision/error metrics
│   └── persistence/                # Clean SessionStore protocol
├── tests/                          # 281 pytest tests (unit, integration, concurrency, Hypothesis)
├── tools/                          # replay_night.py, inspect_rules.py, inspect_session.py, load_test.py
├── frontend/                       # React + TypeScript + Vite Operations Dashboard (16 Vitest tests)
├── Dockerfile                      # Production Python 3.12 container (--workers 1)
├── pyproject.toml                  # Python dependencies & pytest configuration
└── CHECKLIST.md                    # Phase-by-phase completion & verification log
```

---

## Quick Start

### 1. Run the Backend API
```powershell
# Using the project virtualenv
.venv\Scripts\python.exe -m uvicorn nightwatch.app:app --app-dir src --host 0.0.0.0 --port 8000 --workers 1
```
Verify health:
```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
# -> {"status": "ok"}
```

### 2. Run the Frontend Operations Dashboard
```powershell
cd frontend
npm install
npm run dev
```
Open `http://127.0.0.1:5173/` (Vite proxies `/health`, `/decide`, and `/api` to `http://127.0.0.1:8000`).

---

## Testing & Verification

### Backend Tests (281 passing)
```powershell
.venv\Scripts\python.exe -m pytest -q
```
Includes API/schema validation, strict AST evaluator, all 49 features + 80-example Hypothesis differential tests, 300-example Hypothesis ledger invariant tests, Night 0 concurrent OOO `[4, 3]` replay, gap timeout / `STALE_SEQ`, adversarial concurrent withdrawals, and analyst verdict integration tests.

### Frontend Tests & Build (16 passing)
```powershell
npm --prefix frontend run typecheck
npm --prefix frontend run test
npm --prefix frontend run build
```

### Competition CLI Tools
```powershell
# Replay Night 0 (with concurrent OOO wave [4, 3])
.venv\Scripts\python.exe tools\replay_night.py docs\Night_Watch_Night_0.json
.venv\Scripts\python.exe tools\replay_night.py docs\Night_Watch_Night_0.json --url http://127.0.0.1:8000

# Inspect compiled rule ASTs, facts read, and canonical AST hash
.venv\Scripts\python.exe tools\inspect_rules.py docs\Night_Watch_Night_0.json

# Inspect session timeline, balances, holds, and metrics
.venv\Scripts\python.exe tools\inspect_session.py docs\Night_Watch_Night_0.json

# Local load & latency benchmark (10 concurrent sessions x 30-request burst = 310 reqs)
.venv\Scripts\python.exe tools\load_test.py --sessions 10 --burst 30
```
**Measured Benchmark (310 concurrent requests):** `0 errors` · `528.7 RPS` · `p50 1.59 ms` · `p95 2.77 ms` · `p99 3.51 ms`.

---

## Docker & Deployment

```powershell
docker build -t nightwatch:latest .
docker run --rm -p 8000:8000 nightwatch:latest
```

> **Important Deployment Note:** Always run with `--workers 1` on a single always-on instance during the 48-hour evaluation window so all requests for a `session_id` share the same in-memory state.
