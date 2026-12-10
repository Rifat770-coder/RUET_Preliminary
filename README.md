# Night Watch — Deterministic Stateful Fraud-Rule Engine

**RUET CSE Fest 2K27 · Byte City AI Hackathon · Mission 01: Night Watch**

- **Live Deployed Service:** https://team.xenovariants.me
  - Health Check: https://team.xenovariants.me/health
  - Decision Endpoint: `POST https://team.xenovariants.me/decide`
- **Explanation Video:** [Watch Demo & Walkthrough (Google Drive)](https://drive.google.com/file/d/1Dnjjnq061mOZfa3gciGiRoj0J02CsDW7/view?usp=sharing)

Night Watch is a deterministic, stateful real-time banking fraud-rule engine exposed as a public HTTPS API (`GET /health`, `POST /decide`) with a companion React/TypeScript operations dashboard for live monitoring, auditability, and Night 0 replay.

> **Zero Runtime LLM:** No LLM is called in the production request path. Natural-language rules from `SESSION_START` and `RULES_UPDATE` are compiled deterministically into a canonical AST, cached by hash, and evaluated with strict JSON type semantics.

---

## System Architecture

```mermaid
flowchart LR
    Client["Grader / Client"] -->|"GET /health · POST /decide"| API["FastAPI Transport\n(Raw Body Parse)"]
    API --> Val["Strict Validator\n(15 Event Schemas · Exact 400s)"]
    Val --> Reg["SessionRegistry\n(Isolated per session_id)"]
    Reg --> Seq["Per-Session Sequencer\n(Dup · Mismatch · OOO Buffer · Gap Timer · 409 STALE_SEQ)"]
    Seq -->|"Strict seq order"| Proc["Event Processor"]

    Proc -->|"SESSION_START / RULES_UPDATE"| Comp["7-Stage English Compiler\n(AST Validator + Hash Cache)"]
    Proc -->|"ANALYST_VERDICT"| Verd["Verdict Engine\n(Release / Capture / confirmed_fraud)"]
    Proc -->|"Money Events"| Pipe["7-Step Bank Pipeline\n(Money-In -> Freeze -> Funds -> Rules -> Cap -> Freeze -> Apply)"]

    Pipe --> Hist["EventHistory\n(Bisect Window Indices)"]
    Hist --> Feat["Feature Engine\n(49 f.* + 8 Built-ins + 36 event.*)"]
    Comp --> Eval["Strict AST Evaluator"]
    Feat --> Eval
    Pipe --> Ledg["Atomic Ledger\n(Plan / apply_plan)"]
    Ledg --> Resp["Immutable Stored Bytes\n+ Structured JSON Logs & Metrics"]
```

### Core Architectural Layers
1. **Transport & Strict Validation (`app.py`, `validation/`):** Reads raw request bytes directly (preventing FastAPI's automatic `422` validation format from leaking). Enforces strict JSON parsing (rejects `NaN`/`Infinity`, floats-as-integers, `bool`-as-`int`, bad UTF-8), projects only specified fields (ignoring unknown extras), and computes a type-safe SHA-256 canonical payload hash excluding `received_at`.
2. **Per-Session Isolation & Ordering (`session/`):** Each `session_id` owns an isolated `Session` protected by its own `RLock` and `Sequencer` (no global hot-path lock). Arrival order is strictly separated from logical `seq` order:
   - Identical duplicates (already processed *or* currently buffered) return the exact first response bytes without mutating state.
   - Conflicting payloads for an existing/buffered `seq` return `409 PAYLOAD_MISMATCH`.
   - Out-of-order events await an `asyncio.Future` outside the lock so earlier `seq`s and other sessions never block.
   - Multi-slot gaps share per-waiter deadlines bounded at `config.gap_timeout_ms` (never multiplying wait time past the 8 s HTTP limit); late dropped copies return `409 STALE_SEQ`.
3. **Atomic Bank Mechanics (`bank/`):** Every money mutation is pre-computed into an immutable `Plan` and committed atomically via `apply_plan` (all-or-nothing, zero partial state on error). Implements the exact 7-step pipeline:
   - Money-in (`SALARY_CREDIT`, `REMITTANCE_IN`) credits immediately even into frozen accounts.
   - Frozen check (`ACCOUNT_FROZEN`) runs before funds check (`INSUFFICIENT_FUNDS`).
   - Hold capacity is tracked per `(Dhaka date, hour)` bucket, never refunded on verdict, and converts excess holds to `APPROVE` (`HOLD_CAPACITY_EXCEEDED`) while preserving `matched_rules`.
   - `INTERNAL` transfers credit receivers atomically on `APPROVE` or on `ANALYST_VERDICT LEGIT` of an open `HOLD`.
   - `ANALYST_VERDICT FRAUD` releases open holds once and marks `counterparty.confirmed_fraud` on any processed `TRANSFER` regardless of prior decision.
4. **Indexed History & Data-Driven Feature Engine (`history/`, `features/`):** Valid processed events are appended in `seq` order to `EventHistory`, maintaining per-`(key_kind, type, value)` and per-`event_type` time-sorted lists. All **49 official `f.*` features** are declared in a single data-driven `FeatureDef` registry, alongside all **8 built-in facts** and **36 `event.*` paths**.
5. **7-Stage Deterministic English Rule Compiler (`rules/`):**
   1. NFC normalization + double-quoted literal masking (preserves exact case, spacing, and Bangla/Unicode).
   2. Outcome, reason, freeze (DECLINE-only), and stop/continue extraction (condition-first & outcome-first).
   3. Recursive-descent condition group parsing (`All`, `Any_`, `Not`, empty groups, `both`/`either`, colon lists).
   4. Keyword Table semantic resolver (unknown facts compile to missing, never triggering `422`).
   5. Structural AST validation (nesting depth ≤ 5, operator/value types).
   6. Canonical AST SHA-256 hashing.
   7. Thread-safe compiled ruleset cache.

---

## Performance & Optimization Highlights

| Optimization | Impact |
|---|---|
| **Indexed `bisect` History Queries** | Window scans `[t - W, t]` run in `O(log n + k)` instead of full-night linear scans; `BENEFICIARY_ADD` lookups are `O(1)`. |
| **Per-Event Fact Memoization** | Facts referenced by multiple enabled rules are computed at most once per event and echoed directly in `response.facts`. |
| **Canonical Ruleset Compilation Cache** | Identical rulesets across nights hit an in-memory SHA-256 cache in `O(1)` with zero reparsing. |
| **Zero-Await Critical Sections** | Session state mutations run synchronously in microseconds on a single `uvicorn` event loop (`--workers 1`), eliminating IPC and lock contention. |
| **Immutable Stored Response Bytes** | Exact serialized JSON `bytes` are cached per `seq`, making duplicate replies zero-serialization `O(1)` lookups. |
| **Bounded Multi-Slot Gap Timeouts** | Consecutive dropped `seq`s expire together at `gap_timeout_ms` (`1500 ms`), guaranteeing responses stay well below the `8 s` timeout. |

### Measured Benchmark (`tools/load_test.py`)
- **Workload:** 10 concurrent sessions × 30-request burst = **310 concurrent requests**
- **Result:** `0 errors` · **`528.7 RPS`** · **`p50 = 1.59 ms`** · **`p95 = 2.77 ms`** · **`p99 = 3.51 ms`** · `max = 18.95 ms`

---

## Project Structure

```text
RUET_Preliminary/
├── docs/                           # Official specification PDFs, Night 0 JSON, architecture design
├── src/nightwatch/                 # 36 Python modules (FastAPI backend)
│   ├── app.py                      # /health, /decide & structured JSON exception handlers
│   ├── engine.py                   # Orchestrator, structured JSON logging, metrics
│   ├── errors.py                   # Exact 400 / 409 / 422 ApiError & CompilationError contract
│   ├── validation/                 # Strict JSON parser, 15-type schema, canonical payload hash
│   ├── model/                      # Strict Pydantic event models & compiled AST dataclasses
│   ├── session/                    # Session state, SessionRegistry, OOO Sequencer
│   ├── bank/                       # Atomic ledger, 7-step pipeline, analyst verdict processor
│   ├── history/                    # Seq-ordered EventHistory with bisect indices
│   ├── features/                   # 49-feature registry, generic calculator, 8 built-in facts
│   ├── rules/                      # 7-stage deterministic English compiler, cache, strict evaluator
│   ├── obs/                        # Thread-safe latency, decision, and error metrics
│   └── persistence/                # Clean SessionStore protocol abstraction
├── tests/                          # 12 test suites · 281 passing pytest tests
├── tools/                          # replay_night.py, inspect_rules.py, inspect_session.py, load_test.py
├── frontend/                       # React + TypeScript + Vite Operations Dashboard · 16 Vitest tests
├── Dockerfile                      # Production Python 3.12 container (--workers 1)
├── pyproject.toml                  # Dependencies & pytest configuration
└── CHECKLIST.md                    # Phase-by-phase completion & verification log
```

---

## Verification & Quick Start

### Verify the Live Deployment
```powershell
# Health check
Invoke-RestMethod https://team.xenovariants.me/health

# Replay Night 0 (with concurrent OOO wave [4, 3]) against the live service
.venv\Scripts\python.exe tools\replay_night.py docs\Night_Watch_Night_0.json --url https://team.xenovariants.me
```

### Run Backend Locally
```powershell
.venv\Scripts\python.exe -m uvicorn nightwatch.app:app --app-dir src --host 0.0.0.0 --port 8000 --workers 1
```

### Run Full Test Suites
```powershell
# Backend: 281 pytest tests (validation, evaluator, all 49 features + Hypothesis differential,
#          300-example Hypothesis ledger invariants, OOO/gap/STALE_SEQ, concurrency, verdicts, Night 0)
.venv\Scripts\python.exe -m pytest -q

# Frontend: TypeScript check, 16 Vitest + RTL tests, production build
npm --prefix frontend run typecheck
npm --prefix frontend run test
npm --prefix frontend run build
```

### Competition CLI Tools
```powershell
# Replay Night 0 locally (in-process ASGI)
.venv\Scripts\python.exe tools\replay_night.py docs\Night_Watch_Night_0.json

# Inspect compiled rule ASTs, facts read, and canonical AST hash
.venv\Scripts\python.exe tools\inspect_rules.py docs\Night_Watch_Night_0.json

# Inspect session timeline, balances, holds, and metrics
.venv\Scripts\python.exe tools\inspect_session.py docs\Night_Watch_Night_0.json

# Run local concurrent burst load test
.venv\Scripts\python.exe tools\load_test.py --sessions 10 --burst 30
```

### Run Frontend Operations Dashboard Locally
```powershell
cd frontend
npm install
npm run dev
```
Open `http://127.0.0.1:5173/` (proxies `/health`, `/decide`, `/api` to `http://127.0.0.1:8000`). Includes **Command center**, **Sessions**, **Event stream + 6-tab inspection drawer**, **Rules & compiler AST split view**, **Ledger & holds conservation view**, **Night 0 Replay Lab**, and **Diagnostics**.

---

## Docker & Deployment

```powershell
docker build -t nightwatch:latest .
docker run --rm -p 8000:8000 nightwatch:latest
```

> **Deployment Note:** Always run with `--workers 1` on a single always-on instance so all requests for a `session_id` share the same in-memory state across the 48-hour evaluation window.
