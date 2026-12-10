# Night Watch implementation checklist

Design: `docs/Night Watch Design.md` (assumed defaults D1 strictest-wins, D2 strict 422, D3 hash without received_at, D4 floats invalid, D5 generic).

## Phase 1 & 2: scaffolding, strict validation, API shell, session lifecycle: DONE
- [x] venv + dependencies (fastapi, uvicorn, pytest, httpx, hypothesis)
- [x] ApiError contract (all 9 codes)
- [x] strict JSON parse (NaN/Infinity, non-object, bad UTF-8, big ints)
- [x] declarative schema for 15 event types + projection (unknown fields dropped)
- [x] canonical payload hash (D3)
- [x] Pydantic typed event models
- [x] `/health`, raw-body `/decide` (no FastAPI 422 leakage), session isolation

## Phase 3: ledger, money mechanics, rule AST & evaluator: DONE
- [x] `SALARY_CREDIT`, `REMITTANCE_IN`, `TRANSFER`, `MFS_CASHOUT`, `CARD_TXN`, `BILL_PAY`
- [x] Pipeline steps 1–7 (money-in, frozen, funds, rules, hold capacity, freeze, apply)
- [x] `INTERNAL` transfers, `HOLD` reservations, `balance_after`
- [x] Atomic per-session `Plan`/`apply_plan`, concurrency & Hypothesis property tests
- [x] Pure AST (`Compare`, `All`, `Any_`, `Not`) + strict-type evaluator

## Phase 4: data-driven feature engine & event history: DONE
- [x] Seq-ordered `EventHistory` with per-(key, type) bisect window indices
- [x] Data-driven `FeatureDef` registry covering all 49 official `f.*` features
- [x] All 8 built-in facts (including `counterparty.mins_since_beneficiary_add`)
- [x] Exact `[t - W, t]` boundaries, include/exclude current, missing-key & null rules
- [x] Per-feature tests + Hypothesis differential test against naive full-scan reference

## Phase 5: deterministic English rule compiler + cache: DONE
- [x] Stage 1: NFC normalization + double-quoted literal masking (`rules/normalize.py`)
- [x] Stage 2: condition-first & outcome-first extraction (`rules/outcome.py`)
- [x] Stage 3: recursive-descent grouping (`all`/`any`/`not`, empty groups, `both`/`either`, colon lists) (`rules/condition.py`)
- [x] Stage 4: atomic leaf parser & Keyword Table resolver (49 features + 8 built-ins + 36 event fields + unknown facts -> missing) (`rules/resolver.py`)
- [x] Stages 5-7: AST validator, canonical AST hash, thread-safe compiler cache (`rules/compiler.py`)
- [x] Wired as default compiler in `Engine`; Night 0 exact AST & full seq-order replay pass
## Phase 6: out-of-order sequencer, gap timeout, STALE_SEQ, concurrency: DONE
- [x] Per-session `Sequencer` (`session/sequencer.py`) with async `Future` + `loop.call_later` timers (zero blocking across sessions)
- [x] Duplicate identical payload (processed & while buffered) -> exact first response bytes
- [x] Duplicate mismatched payload (processed & while buffered) -> `409 PAYLOAD_MISMATCH`
- [x] Out-of-order buffering & contiguous drain in strict `seq` order
- [x] Single & multi-slot gap timeout bounded at `gap_timeout_ms` + `409 STALE_SEQ`
- [x] Full Night 0 concurrent OOO `[4, 3]` HTTP replay passes exact field-by-field
- [x] Adversarial simultaneous withdrawals & 30-way reversed-order bursts never overdraw
## Phase 7: analyst verdicts (FRAUD/LEGIT), confirmed_fraud, full integration: DONE
- [x] `ANALYST_VERDICT` processor (`bank/verdicts.py`) wired into `Engine`
- [x] `FRAUD` releases open HOLD once; `LEGIT` captures open HOLD once (+ credits INTERNAL receiver)
- [x] `FRAUD` on any processed `TRANSFER` (regardless of prior decision) permanently marks `confirmed_fraud`
- [x] Repeated, future, skipped, and non-money verdicts are safe idempotent ACK no-ops
- [x] Per-Dhaka-hour hold capacity (never refunded on resolution) + `HOLD_CAPACITY_EXCEEDED` + permanent `FREEZE` integration tests
## Phase 8: competition hardening, Night 0 replay, CLI tools, load test, Docker: MOSTLY DONE (Docker daemon offline)
- [x] Observability (`obs/metrics.py`) + enriched structured JSON logs (`engine.py`)
- [x] Persistence port (`persistence/store.py`)
- [x] CLI tools: `tools/replay_night.py`, `tools/inspect_rules.py`, `tools/load_test.py`, `tools/inspect_session.py`
- [x] `Dockerfile` & `README.md`
- [x] Full `pytest` suite: 281 passed, 0 failed
- [x] Night 0 concurrent OOO replay: 100% exact match (both ASGI and live `uvicorn`)
- [x] Load test (310 concurrent requests across 10 sessions): 0 errors, 528.7 RPS, p50=1.59ms, p95=2.77ms, p99=3.51ms
- [x] Live `uvicorn` startup + `/health` & `/decide` verified
- [ ] `docker build -t nightwatch:latest .` — blocked locally because Docker Desktop daemon is not running (`npipe:////./pipe/dockerDesktopLinuxEngine` unavailable); run once Docker Desktop is started.
