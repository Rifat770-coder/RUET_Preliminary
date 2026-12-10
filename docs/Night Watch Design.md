# Night Watch: Final Design (v2, verified against the real documents)

> [!IMPORTANT]
> **Correction to my previous message.** The PDF reader returned "binary file omitted", so I had **not read the two PDFs** when I wrote the earlier summary. I have since extracted their full text (script and outputs are in the `scratch/` folder next to this file) and rebuilt everything below from the real text.
> Wrong or unsupported in the earlier message: feature count (real: **49** concrete features, not 44), event fields (real: **36**, not 33), the recommendation to hash `received_at` into the payload, and my "multi-rule aggregation" rule, which the spec does **not** define (see D1).
> Discard the earlier message; use this document.

Sources: `Night_Watch_Problem_Statement.pdf` (PS), `Night_Watch_Rule_Language.pdf` (RL), `Night_Watch_Night_0.json`.

---

## 0. Open decisions (need your approval; defaults shown)

| # | Question | Why it matters | Default I will implement |
|---|---|---|---|
| **D1** | How do several matched rules (`stop:false`) combine into one decision and one `reason_codes`? **The spec never says.** It only says reasons come "from the matched rules… order matters", `matched_rules` is in evaluation order, and step 6 says "*any* matched DECLINE rule has freeze" (so several can match). | Affects every multi-match event. Night 0 cannot disambiguate (only one rule ever matches). | Severity **DECLINE > HOLD > APPROVE**. `reason_codes` = reasons of matched rules **whose decision equals the winning decision**, in evaluation order, de-duplicated. No match → `[default.reason]`. Isolated in one pure function, so it is a one-line change if you learn otherwise. |
| **D2** | Compile failure policy. PS §8.4 says 422 is **"never the expected answer"**; the expected reply to a ruleset is always ACK. | A 422 always loses that event's checks *and* leaves the wrong ruleset live. Skipping one unparseable rule loses marks only where that rule matters. | Strict spec behaviour is **422 if any enabled rule text cannot be parsed**, but I recommend a flag `COMPILE_POLICY=lenient` (unparseable rule → never matches, still ACK). Your requirement 15 says 422, so default stays **strict** until you approve lenient. |
| **D3** | What counts as "same payload" for duplicate vs `PAYLOAD_MISMATCH`? | `received_at` is "when the server received it" and may differ per delivery. | Compare canonical JSON of the event **excluding `received_at` and fields not listed in PS §7** (they are "ignore them"). Type-tagged so `1 ≠ true ≠ 1.0`. |
| **D4** | JSON floats such as `15000.0` for `amount`/`seq`. | PS says "non-integer" is `INVALID_FIELD`. | Any JSON float → `INVALID_FIELD`, even if whole. Also reject `NaN`/`Infinity` as `MALFORMED_JSON`. |
| **D5** | `SESSION_START` whose `seq` ≠ 1, events after `SESSION_END`, `ts` not increasing. | Unspecified; PS says these do not occur. | Treat generically through the normal sequencer; no special errors. |

---

## 1. Final architecture

Single-process, single-event-loop FastAPI service, in-memory state, pure-function core.

```
HTTP (FastAPI, raw body)  ->  Validator  ->  Session registry  ->  Sequencer (idempotency + ordering)
                                                                        |  (strict seq order, synchronous)
                                                                        v
        Processor:  lifecycle events | money-in | pipeline(money-out) | verdicts
                       |            \________ Ledger / Holds / Freeze / Capacity
                       |             \_______ History (indexed) -> Feature calculator
                       |              \______ Compiled ruleset -> Evaluator
                       v
                 Response builder -> stored immutable bytes -> HTTP
        Cross-cutting: logging, metrics, optional journal (persistence port)
```

Principles: (1) **core is pure and synchronous**, with no I/O and no `await` inside a session's critical section; (2) **arrival order and logical order are separate layers**: only the Sequencer knows about arrival, the Processor only ever sees events in strict `seq` order; (3) FastAPI is used only as transport: **we read the raw body ourselves** so FastAPI's automatic 422 validation can never leak out; (4) `uvicorn --workers 1` (state is in-process; multiple workers would split sessions).

## 2. Directory structure

```
RUET_Preliminary/
  docs/                      (given)
  src/nightwatch/
    app.py                   FastAPI app, /health, /decide, exception->HTTP mapping
    config.py                env flags (COMPILE_POLICY, LOG_LEVEL, JOURNAL_PATH)
    errors.py                ApiError(status, code)
    validation/
      parse.py               strict JSON parse (reject NaN/Infinity/dup keys), object check
      schema.py              per-type field specs -> MALFORMED/MISSING/INVALID/UNKNOWN_TYPE
      canonical.py           type-tagged canonical form + SHA-256 (D3)
    model/
      events.py              frozen dataclasses: Event, Customer, Counterparty...
      responses.py           Decision enum, ResponseBody builder, bytes freezing
      rules.py               AST: Compare/All/Any/Not, CompiledRule, CompiledRuleset
    session/
      registry.py            dict[session_id -> Session], creation, isolation
      session.py             Session state container (section 3)
      sequencer.py           seq machine: duplicate/mismatch/stale/buffer/drain/gap timers
    bank/
      ledger.py              balances, reserve/release/capture, credit
      holds.py               open holds, hour-capacity buckets
      freeze.py              frozen set
      verdicts.py            ANALYST_VERDICT logic + confirmed_fraud set
      pipeline.py            money-out steps 2..7 (section 5)
      processor.py           dispatch by event type
    history/
      journal.py             append-only seq-ordered entries
      index.py               per-key, per-type time-sorted lists (bisect)
    features/
      registry.py            data-driven FeatureDef table (49 rows)
      builtin.py             8 built-in facts, event.<path> resolver
      calculator.py          evaluates only the facts the live ruleset reads
    rules/
      normalize.py  lexicon.py  clauses.py  outcome.py  condition.py
      resolver.py            signature-based phrase->keyword resolver
      compiler.py            staged driver + cache by canonical hash
      evaluator.py           pure strict-type evaluator
      aggregate.py           D1 decision/reason aggregation (isolated)
    obs/  logging.py  metrics.py
    persistence/  port.py (SessionStore, Journal protocols)  memory.py  file_journal.py
  tools/  replay_night.py  inspect_rules.py  load_test.py  inspect_session.py
  tests/  (section 10)
  Dockerfile  pyproject.toml  README.md  CHECKLIST.md
```

## 3. State model (per `session_id`; nothing shared across sessions)

```
Session
  config: night_start, night_end, hold_capacity_per_hour, gap_timeout_ms
  accounts: dict[account_id -> Account(customer_id, available:int, frozen:bool)]
  ruleset: CompiledRuleset            # replaced atomically on successful RULES_UPDATE
  -- sequencing --
  next_seq: int = 1
  results: dict[seq -> Stored(payload_hash, status, body_bytes)]    # immutable, exact first response
  skipped: set[int]                   # slots given up on (gap timeout)
  buffer: dict[seq -> Waiter(payload_hash, event, future, arrived_mono, deadline_mono)]
  -- bank --
  decisions: dict[seq -> DecisionRecord(type, account_id, amount, decision, rail,
                                        counterparty_id, hold_state: NONE|OPEN|RELEASED|CAPTURED)]
  capacity_used: dict[(dhaka_date, hour) -> int]
  confirmed_fraud: set[payee_account_id]
  -- history (valid, processed, seq order) --
  entries: list[HistEntry(seq, ts_epoch:int, type, event)]
  idx[(key_kind, key_value)][event_type] -> (ts_list, entry_list)   # bisect windows
  latest pointers derive from the last element of those lists
```

`Account.available` is the single balance number (after debits, reservations, credits). Held amounts live in `DecisionRecord`; a hold is `OPEN` exactly once and flips to `RELEASED` or `CAPTURED` exactly once, which is what makes "reserve once / release once / capture once" structurally true.

## 4. Event lifecycle

1. **Parse** raw bytes: invalid JSON, `NaN`, or non-object → `400 MALFORMED_JSON`.
2. **Schema validate** (type known? required fields present and non-null? types/enums/timestamps/positive ints?) → `400 UNKNOWN_TYPE | MISSING_FIELD | INVALID_FIELD`. No state touched, `seq` not consumed.
3. **Session lookup**: not `SESSION_START` and no session → `400 UNKNOWN_SESSION`. Money event: `account_id` (and `INTERNAL` counterparty) must be in `config.accounts` → `400 UNKNOWN_ACCOUNT`.
4. **Sequencer** (sync, under the session section): hash payload (D3) then
   - `seq` in `results`: same hash → return stored bytes verbatim; else `409 PAYLOAD_MISMATCH`.
   - `seq` in `buffer`: same hash → attach to the same future; else `409 PAYLOAD_MISMATCH`.
   - `seq < next_seq` (never processed / skipped) → `409 STALE_SEQ`.
   - `seq == next_seq` → process now, then drain consecutive buffered seqs.
   - `seq > next_seq` → buffer and await future (section 7).
5. **Processor** runs the event in logical order (section 5), builds the response, **stores** `(hash, status, bytes)`, appends to history, advances `next_seq`.
6. **Respond** with stored bytes. Log + metrics.

A `422` is stored and consumes its seq (`results[seq]`); a `400` never reaches step 4.

## 5. Decision pipeline (PS §10)

Non-money events (`SESSION_START`, `SESSION_END`, `RULES_UPDATE`, `LOGIN`, `DEVICE_CHANGE`, `SIM_SWAP`, `PASSWORD_RESET`, `BENEFICIARY_ADD`, `ANALYST_VERDICT`) → `{"decision":"ACK","reason_codes":["NONE"],"matched_rules":[],"actions":[]}` after their side effects (compile / verdict / history append).

Money-out (`TRANSFER`, `MFS_CASHOUT`, `CARD_TXN`, `BILL_PAY`) in this exact order:

| Step | Rule | Response |
|---|---|---|
| 1 | money-in (`SALARY_CREDIT`, `REMITTANCE_IN`): credit even if frozen | APPROVE `["NONE"]`, no rules, `balance_after` |
| 2 | account frozen | DECLINE `["ACCOUNT_FROZEN"]`, `matched_rules:[]`, `actions:[]`, no facts |
| 3 | `available < amount` | DECLINE `["INSUFFICIENT_FUNDS"]`, same shape |
| 4 | evaluate live ruleset; compute facts for **every fact read by any enabled rule** (even rules after a stop; excluding `event.*`) | decision + reasons + matched (D1) |
| 5 | final HOLD and `capacity_used[(date,hour)] >= hold_capacity_per_hour` | APPROVE `["HOLD_CAPACITY_EXCEEDED"]`; `matched_rules` unchanged; **no capacity consumed** |
| 6 | final DECLINE and any matched DECLINE rule has `freeze` | `actions=[{"type":"FREEZE","account_id":…}]`, freeze account |
| 7 | apply money: APPROVE debits (+ credits receiver if `INTERNAL`); HOLD reserves and consumes 1 capacity; DECLINE nothing; set `balance_after`; store | |

`ANALYST_VERDICT(ref_seq, verdict)`: if `decisions[ref_seq].decision==HOLD` and state `OPEN`: FRAUD → release to sender; LEGIT → capture (+ credit receiver if `INTERNAL`). Anything else (not HOLD, already resolved, never processed, skipped, future, non-money) → ACK with no effect. Independently, FRAUD on **any processed TRANSFER** adds its `counterparty.account_id` to `confirmed_fraud` (idempotent). Capacity is never refunded.

Night 0 hand-check (seq 6): `mins_since_sim_swap=15`, `counterparty.is_new=true`, `out_count_10m=0`, `failed_logins_45m=2` (logins at 22:40 and 23:03 are inside `[22:35, 23:20]`) → R-ATO-02 false, R-ATO-03 true → HOLD `["ACCOUNT_TAKEOVER"]`, `balance_after=65000`, facts exactly those four. Consistent with the file.

## 6. Locking strategy

- One uvicorn worker, one asyncio loop. Each session's critical section (sequencer + processor) is **fully synchronous with no `await`**, so on a single loop it is atomic and cannot interleave. This removes lock contention and deadlock classes entirely.
- Belt and braces: each `Session` owns a cheap `threading.RLock` taken around the section so a future move to threads stays safe. No global lock; the registry dict is touched only synchronously.
- The only `await` is the buffered waiter's future, outside the critical section.
- Concurrent same-account debits all go through their session's sequencer, so they are applied serially in `seq` order. Overdraft is impossible because step 3 runs against the up-to-date balance.
- CPU work per event is micro-seconds to low milliseconds (indexed history, cached compiled rules), so one loop sustains the ~30-request bursts.

## 7. Out-of-order strategy

- Gap timeout `G = config.gap_timeout_ms` (1500).
- A request with `seq > next_seq` becomes a `Waiter` with `deadline = arrival + G` and awaits its future. One timer per session (`loop.call_at` on the earliest deadline).
- When a missing event arrives, the sequencer processes it and **drains** every consecutive buffered seq, resolving their futures with the stored response.
- On timer fire (deadline of the earliest waiter reached and `next_seq` still missing): add every missing seq below that waiter's seq to `skipped`, set `next_seq` to the waiter's seq, drain. Reschedule for the next earliest deadline.
- **Bounded latency:** each request waits at most `G` plus processing, independent of how many slots were dropped (all slots below an expired waiter are skipped together; later waiters keep their own deadlines). Well under the 8 s limit.
- **Late copy** of a skipped seq (≥4 s later) → `409 STALE_SEQ`. A duplicate of a *buffered* seq joins the same future (no double processing).
- Night 0 wave `[4,3]`: seq 4 buffers; seq 3 arrives, processes, drain processes seq 4. Both return their normal ACK.
- Logical order uses `seq` only; `received_at` is never read. History is therefore always `seq`-ascending, which makes `ts` ascending too (PS §7.2), so bisect windows are valid.

## 8. Rule compiler design

Input texts are spoken English with **no code names**; wording varies by ruleset; hidden nights use other wording, so this is the largest risk (Rule engine 14 + Facts 18 + every downstream decision). Design: a **meaning-based, signature-matching** parser, not sentence regexes. Fully deterministic, no LLM.

Stages (`rules/`):
1. **Normalize**: curly→straight quotes, collapse whitespace, NFC; **mask double-quoted literals** (`"Cash"`, Bangla) into placeholders so case/spacing are preserved exactly; keep digit tokens including negatives.
2. **Outcome/stop extraction**: find decision word (`approve it` / `hold it (for the analysts)` / `decline it`), reason phrase (`as an account takeover`, `as mule activity`, `as a social engineering scam`, `as card testing`, `as a dormant reactivation`, `with no fraud reason`), `freeze the account`, and `don't check any further rules` / `keep checking the rest`. Works outcome-first or outcome-last; removes them to leave the pure condition text. Handles both `don't` and `do not`, straight and curly apostrophes.
3. **Group structure**: recursive descent over `both … and …`, `either … or …`, `all of these: …`, `any one of these: …`, spoken lists (`three things: …`, `either of these two`), `on top of both of those`, `it is not the case that …` (scopes over the group it introduces), and the explicit empty forms ("all of an empty list of conditions… always true", "one of an empty list of values, which is never true"). Max 5 nesting levels (guaranteed by spec).
4. **Leaf parse**: split each atom into *subject phrase* + *comparator phrase* + *value*.
   - Comparators: `or more`/`at least` (gte), `no more than`/`or less` (lte), `more than` (gt), `less than` (lt), `is not equal to`/`is something other than` (neq), `is`/`equals` (eq), `is one of` / `is none of` (in/not_in, incl. 1-element and empty), `contains any of these, ignoring case` (contains_any), `is missing or null` (is_missing).
   - Values: digits (negatives), `true/false/null`, quoted strings, typed forms ("the number 1", "the string "7000""), enum words → canonical enum (`RTGS`, `elderly customers`→`ELDERLY`, `aged 60 or more`→`60+`).
5. **Resolve subject → keyword** with a **slot/signature resolver** (not templates). Extract from the subject: metric kind (count / sum / largest / number of different X / minutes since / latest value), event-type set (via the "four kinds" list, "transfers", "logins"…), key entity ("same account / customer / card / device / payee account"), window N, filters ("failed", "succeeded", "at least 10000", "at most 100", "payee never paid before"), and **current-event inclusion cues** ("also counts", "including this one"). Score each of the 49 feature signatures + 8 built-ins + 36 `event.*` paths; accept the unique best match. If a well-formed comparison has **no** matching keyword (undefined window such as 5 min, "risk score") → emit `Compare(UNKNOWN, …)` which evaluates as **missing** (never 422, never invent).
6. **Validate**: decision/reason/stop present, op/value types consistent, nesting ≤5. A text with no recognizable outcome or an unparseable structure → `CompilationError` → handled per D2.
7. **Cache**: key = SHA-256 of canonical ruleset JSON (version, default, rules); stores compiled AST + the list of facts read by enabled rules (drives `facts` in responses) + canonical AST hash for debugging.

Ordering: skip `enabled:false`; sort by `(priority, id)` by code point; evaluate; `stop` only takes effect when that rule **matches**.

Evaluator (pure): `Compare` with strict types (`type(x) is int` so bool ≠ int; eq/neq need same JSON type; gt/gte/lt/lte need ints on both sides; in/not_in elementwise same-type equality, empty `in`=false, empty `not_in`=true; `contains_any` NFC+casefold substring, non-string fact false, `""` matches any present string, empty list false; `is_missing` true for absent/null). Any missing/null/mismatch → leaf false for every op except `is_missing`; `Not` flips; empty `All`=true, empty `Any`=false.

Developer aids: `tools/inspect_rules.py` prints AST, facts read, hash, and **which phrase matched which keyword** with scores/ambiguities, so wording gaps can be fixed fast.

## 9. Feature registry design

Data-driven `FeatureDef(name, event_types, key, window_min|None, include_current, filter, agg, value_field, empty)`; one generic calculator; no per-feature code except the filter lambdas. Semantics (RL §1.6): history = valid processed events in `seq` order regardless of decision; window = `ts ∈ [t−W·60s, t]` inclusive; a past event counts only if its key equals the current event's key (current event lacks the key → **missing/null**); "earlier" = in history; "inclusion" only when the current event itself qualifies (type, filter, key present). `mins_since_*` = `floor((t − t_prev)/60)` of the **latest** matching earlier event. `last_*` takes the latest matching event and is **missing if that event lacks the field** (not "latest event that has it").

Key kinds: `account`=`account_id`, `customer`=`customer.id`, `card`=`card_id`, `device`=`device_id`, `payee`=`counterparty.account_id`. Distinct counts use `(JSON type, value)` pairs.

| Group | Features (49 total) | Notes |
|---|---|---|
| out_count (account, 4 types, excl current, empty 0) | `out_count_{10,15,20,25,30}m`, `out_cnt_60m` | 6 |
| out_sum (account, 4 types, skip no-amount, empty 0) | `out_sum_{15,30,60,90}m`; `out_sum_30m_inc` (**includes current**); `out_new_sum_90m` (TRANSFER, `first_seen` null/missing) | 6 |
| failed logins (customer, LOGIN, `success==false`) | `failed_25m`, `failed_logins_{20,30,45,60}m` | 5 |
| login/device/people | `devices_60m` (distinct device, customer), `dev_fail_30m`, `dev_people_60m` (LOGIN+TRANSFER by device), `dev_big_60m` (TRANSFER+MFS, amount≥10000) | 4 |
| card (card key) | `card_cnt_5m`, `card_count_10m`, `card_txn_15m`, `card_30m`, `small_card_10m` (amount≤100), `card_max_30m` (excl), `card_max_120m` (**incl**, missing if none) | 7 |
| cash/bill | `cashouts_10m`, `cash_count_60m` (customer key), `cash_max_45m`, `bills_20m`, `agents_90m` (distinct agent, **incl**) | 5 |
| payee/transfer | `payers_60m` (excl), `senders_15m` (**incl**), `senders_to_cp_60m` (**incl**), `cp_senders_30m` (**incl**), `tr_max_60m`, `cust_amt_60m` (TRANSFER+LOGIN, customer) | 6 |
| mins-since | `mins_since_{sim_swap,reset,device_change,login(success=true),fail(success=false)}`, `mins_since_out` | 6 |
| latest value | `last_memo`, `last_out_memo`, `last_reset_method`, `new_device` | 4 |

Built-ins (8): `account.balance` (available just before event), `txn.hour` (Dhaka hour), `txn.geo_is_home` (missing when no `geo`, i.e. CARD/BILL), `txn.amount_pct_of_monthly_avg` (`amount*100 // max(1,avg)`), `counterparty.is_new`, `counterparty.first_seen_days` (Dhaka calendar days; missing if null), `counterparty.confirmed_fraud`, `counterparty.mins_since_beneficiary_add` (latest BENEFICIARY_ADD of this customer with matching account; missing if none). The `counterparty.*` ones are TRANSFER-only (missing otherwise). `event.<path>` resolves the 36 listed paths (absent/null → missing; `""` present).

Speed: per `(key_kind, key_value, event_type)` list with a parallel `ts` list → `bisect` window; "latest" = list tail. Only facts read by enabled rules are computed per event.

## 10. Testing strategy

| Layer | Content |
|---|---|
| API/schema | every 400 code incl. `null` vs absent, bool-as-int, float amounts, bad timestamps, bad enums, unknown extra fields ignored, `NaN`, non-object JSON; 400 consumes no seq and changes no state; FastAPI never emits its own 422 |
| Night 0 | automatic replay with the `ooo [4,3]` wave concurrent, field-by-field diff incl. `facts` |
| Parser | the 3 Night 0 texts + hand-written variants of every §1.7 convention; **round-trip generator** (random AST → English via several paraphrase templates → compile → equal AST hash); unknown-fact (no 422), outcome-first/last, nesting depth 5, empty groups; fuzz on whitespace/quote/apostrophe/case variation |
| Evaluator | strict types (bool/int/str, >32-bit ints), missing/null with `neq`/`not_in` under `not`, NFC/casefold, empty lists, priority and code-point tiebreak, stop semantics |
| Features | every one of 49 + 8 built-ins: exact boundary (`t-W` in, `t-W-1` out), include/exclude current, missing key, empty value, type-distinct counts, `last_*` with null memo; **differential test** against a deliberately naive full-scan reference implementation on random histories |
| Bank | step ordering (frozen before funds before rules), capacity (hour bucket, HOLD→APPROVE not consuming, no refund), HOLD/FRAUD/LEGIT once, INTERNAL approve/hold/legit/fraud, freeze rules, verdict no-op cases (future, skipped, repeated, non-money), confirmed_fraud on declined/approved transfers |
| Ordering | duplicate (identical bytes), duplicate with different `received_at`, mismatch, mismatch on buffered, concurrent duplicate while buffered, OOO, gap timeout (fake clock), multi-slot gap, chained gaps, stale late copy, 422 stored and replayed |
| Concurrency | 30 concurrent same-account debits (never negative), many sessions in parallel, isolation (no state shared), real-uvicorn run, not only in-process ASGI |
| Properties (Hypothesis) | no negative available; conservation (sum of balances + open holds = opening + credits − captured debits); no duplicate seq in history; stored responses never change; frozen accounts never approve money-out |
| Perf | `tools/load_test.py`: p50/p95/p99, ~30-way bursts across many sessions |
| Ops | `docker build`, container start, `/health` |

Environment notes: the system Python's `pip` is currently broken (`No module named pip.__main__`) and the sandbox has no network, so installing FastAPI/pytest/hypothesis will need a repaired pip and a network-enabled install that I would ask you to approve. Docker availability is unverified.

---

## 11. Hidden-test risk register

| # | Risk | Prevention in this design |
|---|---|---|
| 1 | FastAPI auto-returns **422** on bad bodies, wrong status/code | Raw-body parsing and our own validator; global handler maps everything to the exact 400/409/422 table |
| 2 | `True == 1` in Python | `type(x) is int` everywhere, typed canonical hash, typed distinct-value keys |
| 3 | `NaN`/`Infinity`, float amounts, huge ints | strict parser (`parse_constant` rejects), D4, no int-size limits (Python bigint; lift digit limit) |
| 4 | Duplicate with a different `received_at` wrongly flagged as mismatch | D3 excludes `received_at` and unlisted fields from the hash |
| 5 | Duplicate re-processing / state mutation | idempotency check precedes any mutation; stored exact bytes returned |
| 6 | Duplicate arriving while the original is still buffered | attaches to the same future |
| 7 | Same-seq different payload while buffered | immediate `409`, original unaffected |
| 8 | Waiting forever / exceeding 8 s | per-waiter deadline = arrival + G; bounded regardless of number of dropped slots |
| 9 | Late copy of dropped event processed or double-counted | `skipped` set + `seq < next_seq` → `STALE_SEQ`; never enters history |
| 10 | Using `received_at` for order | never read; sequencer uses `seq` only |
| 11 | Feature windows using arrival time | all windows use `ts` epoch seconds, inclusive both ends |
| 12 | Include/exclude-current traps (`payers_60m` vs `senders_to_cp_60m`, `out_sum_30m` vs `_inc`, `card_max_30m` vs `_120m`) | explicit `include_current` per definition + resolver treats inclusion cue as a required slot; per-feature boundary tests |
| 13 | Features missing vs 0 (e.g. `card_max` none = missing, counts none = 0; current event without key = missing) | `empty` and key rules are data in `FeatureDef` |
| 14 | `last_memo` picks "latest with memo" instead of "latest event, missing if it has none" | defined literally; dedicated test |
| 15 | Facts echoed wrongly (including `event.*`, disabled rules, rules after a stop, or on step-2/3 responses) | facts set = union over **enabled** rules of non-`event.*` keywords, computed only for events reaching step 4 |
| 16 | Unknown phrase mis-resolved to a similar keyword (e.g. window 5 min → `card_cnt_5m`, or "20 minutes" ≠ defined) | signature match requires exact window ∈ allowed set; otherwise `UNKNOWN` leaf (missing). The text, not a guess, decides |
| 17 | Wording variants unseen in Night 0 | slot-based resolver + round-trip paraphrase fuzzing + `inspect_rules` ambiguity report; lenient policy option (D2) |
| 18 | Multi-match aggregation undefined (D1) | isolated function, decision needed; default stated |
| 19 | RULES_UPDATE ordering: new rules applied to an event that preceded it by arrival | rules swap occurs when the update is **processed in seq order** |
| 20 | Compile failure state handling | failed START: session exists, empty ruleset (default applies); failed UPDATE: old ruleset kept; 422 stored under seq and replayed for duplicates |
| 21 | Hold capacity mistakes (bucket, refund, HOLD→APPROVE consumption) | `(date,hour)` of event `ts` (Dhaka), consumed only at final HOLD, never refunded |
| 22 | Money double-count on verdicts | hold state machine `OPEN→RELEASED/CAPTURED` once; later verdicts are no-ops |
| 23 | FRAUD on non-HOLD transfer must still mark payee | handled independently of the money effect |
| 24 | Frozen account blocking money-in | step 1 precedes step 2 |
| 25 | INTERNAL receiver credit timing / frozen receiver | credited on APPROVE or LEGIT only, regardless of freeze |
| 26 | Race on same account | serial `seq`-ordered processing in an atomic section |
| 27 | Cross-session leakage | all state under `Session`; no module-level mutable state; isolation tests |
| 28 | `account.balance` meaning | available balance just before the event (after earlier debits/holds/credits) |
| 29 | Dhaka hour / calendar-day math | all timestamps are `+06:00`; convert to epoch ints; date/hour from the fixed offset |
| 30 | Restart / free-tier sleep loses the night | optional append-only journal replay (deterministic), `/health` fast start; documented limitation otherwise |
| 31 | Compile latency inside the 8 s budget | cache by hash, compiler is linear-time with no backtracking explosions |
| 32 | Verdict ordering: `ref_seq` future or a verdict for a skipped slot | no effect; ref lookup by processed `decisions` only |
| 33 | `SESSION_END` then more events / odd `SESSION_START` | D5: treat generically |
| 34 | Unknown fields and customer-profile drift | ignored; unknown fields excluded from hash |
| 35 | Environment: broken pip, no Docker verified | flagged; resolved in Phase 1 before any claim of completion |

## 12. What I need from you

1. Approve or change **D1 to D5** (D1 and D2 matter most).
2. Confirm I may repair/install Python dependencies with network access when we start Phase 1.

No code has been written.
