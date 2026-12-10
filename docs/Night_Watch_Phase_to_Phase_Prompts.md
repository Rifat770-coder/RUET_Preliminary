# Night Watch — Full Phase-to-Phase Prompt Documentation

এই documentation-এ Night Watch hackathon project-এর জন্য master prompt এবং phase-to-phase prompts দেওয়া হলো। Prompts-এর মূল নির্দেশনা পরিবর্তন করা হয়নি। এগুলো ধারাবাহিকভাবে coding AI-কে দিয়ে ব্যবহার করতে হবে।

---

## Master Prompt

```text
You are a senior competitive programming architect, distributed-systems engineer, fraud detection engineer, and production backend developer.

I am participating in the RUET CSE Fest 2K27 Byte City AI Hackathon, Mission 01: Night Watch.

I need to build a highly reliable, deterministic, stateful fraud-rule engine exposed as a public HTTPS API.

The system must implement the exact behavior described in these documents:

1. Night_Watch_Problem_Statement.pdf
2. Night_Watch_Rule_Language.pdf
3. Night_Watch_Night_0.json

The official specification is the only source of truth. Do not invent additional fraud rules or behavior. Do not simplify any requirement unless I explicitly approve it.

My goal is not only to pass Night 0, but to maximize hidden-test performance across:

- Facts and features
- Rule engine correctness
- Concurrency
- Out-of-order delivery
- Taka saved
- Ledger correctness
- Idempotency
- Validation
- Session isolation
- Performance and uptime

Use this technology stack unless there is a strong technical reason to change it:

- Python 3.12
- FastAPI
- Pydantic
- asyncio or carefully designed thread-safe locks
- pytest
- Docker
- PostgreSQL or Redis only if truly necessary
- In-memory state for the first version, with a clean persistence abstraction

Important constraints:

1. The service must expose:
   - GET /health
   - POST /decide

2. Every session_id represents an isolated simulated banking night.

3. Events contain seq, ts, received_at, and type.

4. Events can be duplicated, delayed, missing, concurrent, and out of order.

5. Duplicate events with the same seq and identical payload must return exactly the first response without reprocessing.

6. The same seq with a different payload must return PAYLOAD_MISMATCH.

7. Logical ordering must use seq, not received_at.

8. Historical feature windows must use event ts.

9. Balances, holds, freezes, analyst verdicts, and event history must remain correct under concurrent requests.

10. Rules arrive as natural-language English in SESSION_START and RULES_UPDATE.

11. Rules must be compiled deterministically according to the Rule Language document.

12. Do not use an LLM at request time for decisions. Runtime decisions must be deterministic and fast. If an LLM is used during development, use it only to generate or review parser tests, not in the production request path.

13. Implement strict type semantics and missing-fact semantics exactly as specified.

14. Incoming money, money-out events, HOLD reservations, DECLINE, FREEZE, ANALYST_VERDICT, capacity limits, and INTERNAL transfers must follow the official mechanics exactly.

15. If a valid ruleset cannot be compiled, return HTTP 422 with:
   {"error": "COMPILATION_FAILED"}
   and preserve the specified state behavior.

16. Unknown or invalid input must return the exact status and error code required by the specification.

17. Do not hardcode the Night 0 answers. Use Night 0 only as a regression test.

Architecture requirements:

Design the system as separate modules:

- API and HTTP handling
- Request validation
- Session manager
- Event ordering and gap handling
- Idempotency
- Ledger and account state
- Holds and reservations
- Freeze manager
- Analyst verdict processor
- Event history
- Feature registry and feature calculator
- Natural-language rule compiler
- Rule AST and evaluator
- Decision pipeline
- Response builder
- Observability and diagnostics

Before writing implementation code, do the following:

A. Read and summarize all three uploaded files.
B. Extract every exact requirement and convert it into an implementation checklist.
C. Identify ambiguous or high-risk areas.
D. Propose a production-grade architecture.
E. Propose a data model for session state, account state, holds, history, rules, and cached responses.
F. Propose an event-ordering strategy that respects the gap timeout without blocking requests indefinitely.
G. Propose a deterministic natural-language parser strategy.
H. Propose a complete feature registry based on the keyword table.
I. Propose a testing matrix.
J. Propose a plan for performance, concurrency, deployment, and observability.

Do not start coding until the design is internally consistent.

Implementation rules:

- Use typed models.
- Keep pure functions pure wherever possible.
- Keep rule evaluation deterministic.
- Make all money mutations atomic.
- Use per-session locks rather than one global lock where possible.
- Make duplicate handling happen before any state mutation.
- Store the exact first response for every processed seq.
- Keep raw payload hashes for mismatch detection.
- Preserve valid event history in seq order.
- Clearly separate event arrival order from logical processing order.
- Never silently swallow exceptions.
- Add structured logs with session_id, seq, event type, ruleset version, decision, balance, and processing latency.
- Avoid excessive database queries in the hot path.
- Add metrics for latency, parse failures, rule matches, holds, declines, duplicates, stale events, and errors.
- Do not expose secrets or sensitive internal state in API responses.

Rule engine requirements:

Create an internal AST with nodes such as:

- Compare
- All
- Any
- Not

Support all official operators:

- eq
- neq
- gt
- gte
- lt
- lte
- in
- not_in
- contains_any
- is_missing

Implement strict JSON type handling.

Implement exact missing/null behavior.

Implement rule priority ordering and tie-breaking exactly.

Implement outcome parsing:

- APPROVE
- HOLD
- DECLINE
- reason codes
- freeze
- stop / continue

Implement robust parsing for wording variation allowed by the rule-language specification, including:

- at least X
- X or more
- X or less
- more than X
- less than X
- both ... and ...
- either ... or ...
- all of these
- any one of these
- never paid before
- SIM swapped within the specified time
- keep checking the rest
- don't check any further rules

Do not rely only on fragile full-sentence regexes. Use a staged parser:

1. Normalize and tokenize safely.
2. Extract outcome and stop/freeze clauses.
3. Parse condition groups.
4. Resolve phrases against the keyword table.
5. Produce AST.
6. Validate the compiled structure.
7. Cache compiled rules by ruleset version and canonical ruleset hash.

Feature engine requirements:

Build a data-driven FeatureDefinition registry. Each feature definition should specify:

- feature name
- relevant event types
- join key
- time window
- inclusive or exclusive current-event behavior
- filters
- aggregation
- empty result
- missing result rules

Support every feature in the official keyword table, not only Night 0 features.

Feature calculation must:

- use valid processed history only
- use logical seq order for history
- use event ts for time windows
- use inclusive window boundaries exactly
- support current-event inclusion where specified
- return missing when required
- never invent unsupported features

Testing requirements:

Create a comprehensive test suite before claiming completion.

At minimum include:

1. API tests
2. Schema validation tests
3. Night 0 full replay test
4. Rule parser tests
5. AST evaluator tests
6. Strict type and missing fact tests
7. Every feature test
8. Ledger tests
9. HOLD and analyst verdict tests
10. Freeze tests
11. INTERNAL transfer tests
12. Capacity tests
13. Duplicate tests
14. Payload mismatch tests
15. Out-of-order tests
16. Gap timeout tests
17. Stale sequence tests
18. Multiple-session isolation tests
19. Concurrent same-account debit tests
20. Concurrent different-session tests
21. Load and latency tests
22. Property-based tests for ledger invariants
23. Fuzz tests for allowed rule wording

Add invariants such as:

- approved debit never makes available balance negative
- a HOLD reserves exactly once
- a duplicate causes no additional state mutation
- FRAUD releases a reservation exactly once
- LEGIT captures a reservation exactly once
- frozen accounts never approve money-out events
- incoming money can credit frozen accounts
- sessions never share state
- stored responses are immutable
- event history contains no duplicate seq
- total ledger balance is conserved except for declared external money movements

Development workflow:

Work in phases. After each phase:

1. Show changed files.
2. Explain design decisions.
3. Run tests.
4. Report failures honestly.
5. Do not move to the next phase while critical tests fail.
6. Update the implementation checklist.
7. Review for hidden-test risks.

The implementation should be competition-focused:

- prioritize exactness over unnecessary features
- minimize hot-path latency
- avoid external runtime dependencies
- use deterministic behavior
- optimize for hidden tests
- make debugging easy during the contest
- provide a replay tool for JSON nights
- provide a local load-test tool
- provide a rule compilation inspection command
- provide an event timeline/state inspection tool for local debugging

Potential competitive differentiators, without violating the specification:

- deterministic parser with canonical AST hashing
- precompiled ruleset cache
- data-driven feature engine
- per-session actor/lock model
- immutable event journal
- fast indexed history queries
- property-based ledger verification
- automatic Night 0 replay
- differential testing against a reference implementation
- explainable internal decision traces
- robust metrics and latency profiling
- graceful recovery and state snapshotting
- adversarial test generation for hidden-test-like scenarios

Never claim the project is complete unless:

- Night 0 passes exactly
- all official event types are handled
- all keyword-table features are implemented
- duplicate and out-of-order behavior is tested
- concurrency tests pass
- the service starts successfully
- /health is correct
- /decide returns valid responses
- Docker build succeeds
- latency is measured
- all known failures are documented

Start now with analysis only. Do not write code yet.
```

---

## Phase 1 — Architecture

```text
Based on the official Night Watch documents and the master requirements, produce:

1. Final project architecture
2. Directory structure
3. State model
4. Event lifecycle
5. Decision pipeline
6. Locking strategy
7. Out-of-order strategy
8. Rule compiler design
9. Feature registry design
10. Testing strategy

Do not write implementation code yet. Explicitly identify every hidden-test risk and how the design prevents it.
```

---

## Phase 2 — Basic implementation

```text
Implement Phase 1 only:

- FastAPI application
- GET /health
- POST /decide
- Pydantic request models
- session creation through SESSION_START
- SESSION_END
- non-money event ACK responses
- session isolation
- structured error responses
- unit tests

Do not implement the full rule parser yet.
Do not hardcode Night 0 results.
Run the tests and show the result.
```

---

## Phase 3 — Ledger

```text
Implement the ledger and money mechanics according to the official specification.

Support:

- SALARY_CREDIT
- REMITTANCE_IN
- TRANSFER
- MFS_CASHOUT
- CARD_TXN
- BILL_PAY
- APPROVE
- DECLINE
- HOLD reservation
- insufficient funds
- frozen account
- INTERNAL transfer
- balance_after

Add atomic per-session state mutation and invariant/property tests.

Do not implement natural-language parsing yet. Use a temporary manually constructed rule AST only for testing.
```

---

## Phase 4 — Feature engine

```text
Implement a generic data-driven feature engine from the official keyword table.

Requirements:

- every official feature must be represented
- exact event-type filters
- exact join keys
- exact time windows
- exact current-event inclusion behavior
- exact missing/zero behavior
- event.ts-based calculation
- logical history order
- strict type handling

Create one test per feature and additional boundary tests for t-W, t, missing values, nulls, and current-event inclusion.
```

---

## Phase 5 — Rule parser

```text
Implement the deterministic English rule compiler based only on the official Rule Language document.

Use:

- staged parsing
- canonical AST
- explicit keyword mapping
- strict operator semantics
- outcome parsing
- freeze parsing
- stop/continue parsing
- deterministic compilation errors
- compiled ruleset cache

First implement and test the exact Night 0 rules. Then add wording-variation tests based on all conventions allowed by the specification.

Do not use an LLM in the production request path.
```

---

## Phase 6 — Ordering and concurrency

```text
Implement robust handling for:

- duplicate identical payload
- duplicate mismatched payload
- out-of-order delivery
- missing sequence gap
- gap timeout
- stale sequence
- concurrent requests for the same session
- concurrent requests for different sessions

Use per-session synchronization.

Create adversarial tests where two withdrawals arrive simultaneously and verify that the ledger never approves more money than available.
```

---

## Phase 7 — Analyst consequences

```text
Implement:

- HOLD capacity per Dhaka clock hour
- HOLD_CAPACITY_EXCEEDED
- ANALYST_VERDICT FRAUD
- ANALYST_VERDICT LEGIT
- release and capture behavior
- INTERNAL transfer consequences
- confirmed_fraud payees
- repeated verdict idempotency
- frozen accounts

Add full integration tests.
```

---

## Phase 8 — Competition hardening

```text
Perform a competition-grade review.

Check:

- every official requirement
- every official event type
- every keyword-table feature
- every error code
- all response fields
- duplicate semantics
- out-of-order semantics
- timestamp semantics
- concurrency
- session isolation
- latency
- memory growth
- parser robustness
- deployment failure modes

Then:

1. Run Night 0 replay.
2. Run all tests.
3. Run load tests.
4. Build Docker image.
5. Start the service.
6. Test /health and /decide.
7. Produce a final risk report with remaining weaknesses.
```

---

## ব্যবহার করার নিয়ম

প্রথমে uploaded specification documents এবং এই Master Prompt coding AI-কে দেবে। AI-কে প্রথমে শুধু analysis এবং architecture দিতে বলবে; সরাসরি code লিখতে বলবে না। Architecture review করার পরে Phase 2 থেকে একে একে prompt দেবে। প্রতিটি phase শেষ না হওয়া পর্যন্ত পরের phase শুরু করবে না। প্রতিটি phase-এর শেষে tests, failures, changed files এবং hidden-test risks চাইবে।

Competition-এর জন্য runtime decision path-এ LLM ব্যবহার না করে deterministic parser এবং evaluator ব্যবহার করবে। Night 0 hardcode করবে না; এটিকে regression test হিসেবে ব্যবহার করবে।
