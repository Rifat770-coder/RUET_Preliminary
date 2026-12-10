"""Engine: session lifecycle, sequencer (ordering + idempotency + gap timeout), money mechanics, rules.

Events are validated before entering the sequencer (400 errors consume no seq and touch no state).
Every session is synchronized independently with its own lock and sequencer.
"""
from __future__ import annotations

import json
import logging
import time
from typing import Any, Callable

from .bank.ledger import apply_plan
from .bank.pipeline import decide_money
from .bank.verdicts import apply_analyst_verdict
from .errors import (
    ApiError, CompilationError, payload_mismatch, unknown_account, unknown_session,
)
from .model.events import Ruleset, RulesUpdate, SessionStart, to_event
from .model.rules import CompiledRuleset, empty_ruleset
from .obs.metrics import AuditEntry, Metrics
from .persistence.store import SessionStore
from .rules.compiler import RuleCompiler
from .session.registry import SessionRegistry
from .session.sequencer import Sequencer
from .session.session import Session, Stored
from .validation.canonical import payload_hash
from .validation.schema import MONEY_TYPES

log = logging.getLogger("nightwatch")

ACK_BODY: bytes = json.dumps(
    {"decision": "ACK", "reason_codes": ["NONE"], "matched_rules": [], "actions": []},
    separators=(",", ":"),
).encode()
COMPILATION_FAILED: bytes = b'{"error":"COMPILATION_FAILED"}'

Compiler = Callable[[Ruleset], CompiledRuleset]


def no_rules_compiler(rs: Ruleset) -> CompiledRuleset:
    """Placeholder helper: ruleset with only its default."""
    return empty_ruleset(rs.version, rs.default.decision, rs.default.reason)


def _dumps(obj: Any) -> bytes:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


class Engine:
    def __init__(
        self,
        compiler: Compiler | None = None,
        clock: Callable[[], float] = time.monotonic,
        store: SessionStore | None = None,
    ) -> None:
        self.registry: SessionStore = store if store is not None else SessionRegistry()
        self.compiler: Compiler = compiler if compiler is not None else RuleCompiler()
        self.sequencer = Sequencer(clock=clock)
        self.metrics = Metrics()

    async def handle(self, projected: dict[str, Any]) -> tuple[int, bytes]:
        t0 = time.perf_counter()
        try:
            status, body = await self._handle_async(projected)
        except ApiError as exc:
            self._record_and_log(projected, exc.status, None, t0, error=exc.code)
            raise
        except Exception:
            self._record_and_log(projected, 500, None, t0, error="INTERNAL_ERROR")
            raise
        self._record_and_log(projected, status, body, t0)
        return status, body

    def handle_sync(self, projected: dict[str, Any]) -> tuple[int, bytes]:
        t0 = time.perf_counter()
        try:
            status, body = self._handle_sync(projected)
        except ApiError as exc:
            self._record_and_log(projected, exc.status, None, t0, error=exc.code)
            raise
        except Exception:
            self._record_and_log(projected, 500, None, t0, error="INTERNAL_ERROR")
            raise
        self._record_and_log(projected, status, body, t0)
        return status, body

    # -- session lookup / creation + pre-sequencer 400 checks -----------------
    def _resolve_session(self, p: dict[str, Any]) -> tuple[Session, tuple[int, bytes] | None]:
        etype: str = p["type"]
        sid: str = p["session_id"]
        session = self.registry.get(sid)

        if etype == "SESSION_START" and session is None:
            new = Session.from_config(sid, to_event(p).config)  # type: ignore[union-attr]
            new.lock.acquire()
            try:
                if self.registry.put_if_absent(new):
                    return new, self._start(new, p)
            finally:
                new.lock.release()
            session = self.registry.get(sid)

        if session is None:
            raise unknown_session()

        # 400 UNKNOWN_ACCOUNT must happen BEFORE sequencing so it consumes no seq
        if etype in MONEY_TYPES:
            self._check_accounts(session, p)
        return session, None

    async def _handle_async(self, p: dict[str, Any]) -> tuple[int, bytes]:
        session, early = self._resolve_session(p)
        if early is not None:
            return early
        return await self.sequencer.submit_async(session, p, self._apply_in_order)

    def _handle_sync(self, p: dict[str, Any]) -> tuple[int, bytes]:
        session, early = self._resolve_session(p)
        if early is not None:
            return early
        return self.sequencer.submit_sync(session, p, self._apply_in_order)

    # -- logical seq-ordered event execution (called under session.lock) ------
    def _start(self, session: Session, p: dict[str, Any]) -> tuple[int, bytes]:
        event = to_event(p)
        assert isinstance(event, SessionStart)
        session.next_seq = p["seq"] + 1
        try:
            session.compiled = self.compiler(event.config.rules)
            session.history.append(p)
            return self._store(session, p, 200, ACK_BODY)
        except CompilationError:
            # night exists with config + accounts, but no rules: defaults apply
            return self._store(session, p, 422, COMPILATION_FAILED)

    def _apply_in_order(self, session: Session, p: dict[str, Any]) -> tuple[int, bytes]:
        etype: str = p["type"]
        if etype == "SESSION_START":
            raise payload_mismatch()  # never reset an existing night (D5 interim)
        if etype in MONEY_TYPES:
            body, plan = decide_money(session, p)
            apply_plan(session, plan)
            session.history.append(p)
            return self._store(session, p, 200, _dumps(body))
        if etype == "RULES_UPDATE":
            event = to_event(p)
            assert isinstance(event, RulesUpdate)
            try:
                compiled = self.compiler(event.rules)
            except CompilationError:
                return self._store(session, p, 422, COMPILATION_FAILED)  # old ruleset stays
            session.ruleset, session.compiled = event.rules, compiled
        elif etype == "ANALYST_VERDICT":
            apply_analyst_verdict(session, p)
        elif etype == "SESSION_END":
            session.ended = True
        # LOGIN, DEVICE_CHANGE, SIM_SWAP, PASSWORD_RESET, BENEFICIARY_ADD: ACK only
        session.history.append(p)
        return self._store(session, p, 200, ACK_BODY)

    @staticmethod
    def _store(session: Session, p: dict[str, Any], status: int, body: bytes) -> tuple[int, bytes]:
        session.results[p["seq"]] = Stored(payload_hash(p), status, body)
        return status, body

    @staticmethod
    def _check_accounts(session: Session, p: dict[str, Any]) -> None:
        if p["account_id"] not in session.accounts:
            raise unknown_account()
        if p["type"] == "TRANSFER" and p["rail"] == "INTERNAL":
            if p["counterparty"]["account_id"] not in session.accounts:
                raise unknown_account()

    def _record_and_log(
        self, p: dict[str, Any], status: int, body: bytes | None, t0: float, error: str | None = None
    ) -> None:
        latency_ms = round((time.perf_counter() - t0) * 1000, 3)
        session = self.registry.get(p.get("session_id", ""))
        version = session.compiled.version if session is not None else None
        decision: str | None = None
        balance_after: int | None = None

        if error is not None:
            self.metrics.record_error(error, latency_ms)
            resp_obj: dict[str, Any] = {"error": error}
            proc_state = "STALE_SEQ" if error == "STALE_SEQ" else "VALIDATION_ERROR"
            reason_codes: list[str] = []
            matched_rules: list[str] = []
            has_freeze = False
        elif status == 422:
            self.metrics.record_error("COMPILATION_FAILED", latency_ms)
            resp_obj = {"error": "COMPILATION_FAILED"}
            proc_state = "COMPILATION_FAILED"
            reason_codes = []
            matched_rules = []
            has_freeze = False
        elif body is not None:
            resp_obj = json.loads(body)
            decision = resp_obj.get("decision")
            balance_after = resp_obj.get("balance_after")
            reason_codes = list(resp_obj.get("reason_codes", ()))
            matched_rules = list(resp_obj.get("matched_rules", ()))
            has_freeze = any(a.get("type") == "FREEZE" for a in resp_obj.get("actions", ()))
            proc_state = "OUT_OF_ORDER" if latency_ms >= 15.0 and status == 200 else "PROCESSED"
            self.metrics.record_success(decision or "ACK", len(matched_rules), latency_ms)
        else:
            resp_obj = {}
            proc_state = "PROCESSED"
            reason_codes = []
            matched_rules = []
            has_freeze = False

        cust = p.get("customer")
        self.metrics.record_audit(
            AuditEntry(
                session_id=str(p.get("session_id", "")),
                seq=int(p.get("seq", 0)),
                arrival_time=str(p.get("received_at", p.get("ts", ""))),
                event_ts=str(p.get("ts", "")),
                type=str(p.get("type", "")),
                account_id=p.get("account_id"),
                customer_id=cust.get("id") if isinstance(cust, dict) else None,
                processing_state=proc_state,
                http_status=status,
                decision=decision,
                reason_codes=reason_codes,
                matched_rules=matched_rules,
                has_freeze_action=has_freeze,
                balance_after=balance_after,
                latency_ms=latency_ms,
                ruleset_version=version,
                error_code=error or ("COMPILATION_FAILED" if status == 422 else None),
                payload=dict(p),
                response=resp_obj,
            )
        )

        log.info(
            json.dumps(
                {
                    "session_id": p.get("session_id"),
                    "seq": p.get("seq"),
                    "type": p.get("type"),
                    "ruleset_version": version,
                    "status": status,
                    "decision": decision,
                    "balance_after": balance_after,
                    "error": error,
                    "latency_ms": latency_ms,
                }
            )
        )
