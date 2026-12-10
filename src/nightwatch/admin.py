"""Strictly read-only /api/admin/* telemetry endpoints for the Night Watch Operations Dashboard.

Never mutates session, ledger, hold, or ruleset state. Never interferes with GET /health or POST /decide.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from .engine import Engine
from .model.rules import leaves
from .obs.metrics import AuditEntry
from .rules.compiler import ast_canonical_hash, compiled_rule_to_dict
from .session.session import Session

DHAKA = timezone(timedelta(hours=6))


def _engine(request: Request) -> Engine:
    eng = request.app.state.engine
    if not isinstance(eng, Engine):
        raise HTTPException(status_code=501, detail="Admin telemetry unavailable for custom engine")
    return eng


def _audit_to_event_record(a: AuditEntry) -> dict[str, Any]:
    return {
        "sessionId": a.session_id,
        "seq": a.seq,
        "arrivalTime": a.arrival_time,
        "eventTs": a.event_ts,
        "type": a.type,
        "accountId": a.account_id,
        "customerId": a.customer_id,
        "processingState": a.processing_state,
        "httpStatus": a.http_status,
        "decision": a.decision,
        "reasonCodes": a.reason_codes,
        "matchedRules": a.matched_rules,
        "hasFreezeAction": a.has_freeze_action,
        "balanceAfter": a.balance_after,
        "latencyMs": a.latency_ms,
        "rulesetVersion": a.ruleset_version,
        "errorCode": a.error_code,
    }


def _session_summary(s: Session, audits: list[AuditEntry]) -> dict[str, Any]:
    sess_audits = [a for a in audits if a.session_id == s.session_id]
    has_compile_err = any(a.http_status == 422 for a in sess_audits)
    has_gap = len(s.buffer) > 0
    open_holds = sum(1 for r in s.decisions.values() if r.hold_state == "OPEN")
    frozen = sum(1 for a in s.accounts.values() if a.frozen)
    last_ts = sess_audits[-1].event_ts if sess_audits else s.config.night_start
    status = "error" if has_compile_err else ("completed" if s.ended else "active")
    return {
        "sessionId": s.session_id,
        "night": None,
        "status": status,
        "nextExpectedSeq": s.next_seq,
        "lastProcessedSeq": max(s.results) if s.results else 0,
        "rulesetVersion": s.compiled.version,
        "accountCount": len(s.accounts),
        "openHolds": open_holds,
        "frozenAccountCount": frozen,
        "lastActivity": last_ts,
        "hasGapWait": has_gap,
        "hasCompileError": has_compile_err,
    }


def _session_ruleset(s: Session) -> dict[str, Any]:
    compiled_by_id = {r.id: r for r in s.compiled.rules}
    rules_view: list[dict[str, Any]] = []
    for spec in s.ruleset.rules:
        cr = compiled_by_id.get(spec.id)
        if not spec.enabled:
            rules_view.append({
                "id": spec.id, "priority": spec.priority, "enabled": False,
                "originalText": spec.text, "compileStatus": "disabled",
                "ast": None, "decision": None, "reason": None, "freeze": False, "stop": None, "factsUsed": [],
            })
        elif cr is not None:
            d = compiled_rule_to_dict(cr)
            facts_used = list(dict.fromkeys(leaf.fact for leaf in leaves(cr.when)))
            rules_view.append({
                "id": cr.id, "priority": cr.priority, "enabled": True,
                "originalText": spec.text, "compileStatus": "compiled",
                "ast": d["when"], "decision": cr.then.decision, "reason": cr.then.reason,
                "freeze": cr.then.freeze, "stop": cr.stop, "factsUsed": facts_used,
            })
        else:
            rules_view.append({
                "id": spec.id, "priority": spec.priority, "enabled": True,
                "originalText": spec.text, "compileStatus": "failed",
                "ast": None, "decision": None, "reason": None, "freeze": False, "stop": None, "factsUsed": [],
            })
    return {
        "sessionId": s.session_id,
        "version": s.compiled.version,
        "astHash": ast_canonical_hash(s.compiled)[:16],
        "defaultDecision": s.compiled.default_decision,
        "defaultReason": s.compiled.default_reason,
        "compileStatus": "compiled",
        "rules": rules_view,
        "factsReadByEnabled": list(s.compiled.facts_read),
    }


def _session_ledger(s: Session, audits: list[AuditEntry]) -> dict[str, Any]:
    opening_map = {a.account_id: a.balance for a in s.config.accounts}
    credits: dict[str, int] = {aid: 0 for aid in s.accounts}
    debits: dict[str, int] = {aid: 0 for aid in s.accounts}
    reserved: dict[str, int] = {aid: 0 for aid in s.accounts}
    open_hold_cnt: dict[str, int] = {aid: 0 for aid in s.accounts}
    last_ts: dict[str, str | None] = {aid: None for aid in s.accounts}

    # Compute credits/debits from processed history & decisions
    timeline: list[dict[str, Any]] = []
    for entry in s.history.entries:
        ev = entry.event
        aid = ev.get("account_id")
        if aid in last_ts:
            last_ts[aid] = ev.get("ts")
        if entry.type in ("SALARY_CREDIT", "REMITTANCE_IN") and aid in credits:
            amt = int(ev["amount"])
            credits[aid] += amt

    for rec in s.decisions.values():
        if rec.decision == "APPROVE":
            debits[rec.account_id] = debits.get(rec.account_id, 0) + rec.amount
            if rec.receiver and rec.receiver in credits:
                credits[rec.receiver] += rec.amount
        elif rec.decision == "HOLD":
            if rec.hold_state == "OPEN":
                reserved[rec.account_id] = reserved.get(rec.account_id, 0) + rec.amount
                open_hold_cnt[rec.account_id] = open_hold_cnt.get(rec.account_id, 0) + 1
            elif rec.hold_state == "CAPTURED":
                debits[rec.account_id] = debits.get(rec.account_id, 0) + rec.amount
                if rec.receiver and rec.receiver in credits:
                    credits[rec.receiver] += rec.amount

    for a in audits:
        if a.session_id == s.session_id and a.account_id and a.balance_after is not None:
            amt = int(a.payload.get("amount", 0))
            delta = amt if a.type in ("SALARY_CREDIT", "REMITTANCE_IN") else (-amt if a.decision in ("APPROVE", "HOLD") else 0)
            timeline.append({
                "seq": a.seq, "ts": a.event_ts, "accountId": a.account_id,
                "type": a.type, "decision": a.decision or str(a.http_status),
                "delta": delta, "availableAfter": a.balance_after,
                "note": ", ".join(a.reason_codes) if a.reason_codes else "Processed",
            })

    accounts_view = [
        {
            "accountId": aid,
            "customerId": acc.customer_id,
            "openingBalance": opening_map.get(aid, acc.available),
            "incomingCredits": credits.get(aid, 0),
            "approvedDebits": debits.get(aid, 0),
            "reservedAmount": reserved.get(aid, 0),
            "availableBalance": acc.available,
            "frozen": acc.frozen,
            "openHolds": open_hold_cnt.get(aid, 0),
            "lastEventTs": last_ts.get(aid),
        }
        for aid, acc in s.accounts.items()
    ]

    holds_view = []
    for rec in s.decisions.values():
        if rec.hold_state is not None:
            matching_audit = next((a for a in audits if a.session_id == s.session_id and a.seq == rec.seq), None)
            created = matching_audit.event_ts if matching_audit else s.config.night_start
            holds_view.append({
                "seq": rec.seq,
                "sessionId": s.session_id,
                "accountId": rec.account_id,
                "amount": rec.amount,
                "eventType": rec.type,
                "createdAt": created,
                "capacityHour": f"{created[:10]} {created[11:13]}:00+06",
                "status": rec.hold_state,
                "verdict": "FRAUD" if rec.hold_state == "RELEASED" else ("LEGIT" if rec.hold_state == "CAPTURED" else None),
                "resolutionTime": None,
                "isInternal": rec.receiver is not None,
                "receiverAccountId": rec.receiver,
            })

    return {
        "sessionId": s.session_id,
        "accounts": accounts_view,
        "holds": holds_view,
        "timeline": timeline,
        "holdCapacityPerHour": s.config.hold_capacity_per_hour,
        "confirmedFraudPayees": sorted(s.confirmed_fraud),
    }


def build_admin_router() -> APIRouter:
    router = APIRouter(prefix="/api/admin", tags=["admin"])

    @router.get("/overview")
    async def overview(request: Request) -> dict[str, Any]:
        eng = _engine(request)
        snap = eng.metrics.snapshot()
        sessions = eng.registry.all_sessions()
        audits = eng.metrics.audit_entries()
        open_holds = sum(1 for s in sessions for r in s.decisions.values() if r.hold_state == "OPEN")
        frozen = sum(1 for s in sessions for a in s.accounts.values() if a.frozen)
        active = sum(1 for s in sessions if not s.ended)

        attention: list[dict[str, Any]] = []
        gap_sessions = [s.session_id for s in sessions if s.buffer]
        if gap_sessions:
            attention.append({
                "id": "att-gap", "severity": "signal",
                "summary": f"{len(gap_sessions)} session(s) waiting on a sequence gap",
                "detail": ", ".join(gap_sessions[:5]), "linkTo": "/sessions",
            })
        if snap["parse_failures_total"]:
            attention.append({
                "id": "att-compile", "severity": "risk",
                "summary": f"{snap['parse_failures_total']} ruleset compilation failure(s) (422)",
                "detail": "Previous ruleset remained in force", "linkTo": "/rules",
            })
        if snap["stale_seq_total"]:
            attention.append({
                "id": "att-stale", "severity": "risk",
                "summary": f"{snap['stale_seq_total']} stale-sequence rejection(s) (409 STALE_SEQ)",
                "detail": "Late events arrived after gap timeout", "linkTo": "/events",
            })
        if open_holds > 0:
            attention.append({
                "id": "att-holds", "severity": "hold",
                "summary": f"{open_holds} open hold(s) awaiting analyst verdict",
                "detail": "Inspect reservations and Dhaka hour capacity", "linkTo": "/ledger",
            })

        now_str = datetime.now(DHAKA).strftime("%H:%M:%S")
        lat = snap["latency_ms"]
        return {
            "health": "healthy",
            "latencyMs": lat,
            "requestsPerMin": snap["requests_total"],
            "activeSessions": active,
            "eventsProcessed": snap["requests_total"],
            "duplicateEvents": snap["duplicates_total"],
            "outOfOrderEvents": eng.metrics.out_of_order_total,
            "openHolds": open_holds,
            "frozenAccounts": frozen,
            "compileFailures": snap["parse_failures_total"],
            "decisionDistribution": snap["decisions"],
            "latencySeries": [{"time": now_str[:5], "p50": lat["p50"], "p95": lat["p95"], "p99": lat["p99"]}],
            "attentionItems": attention,
            "recentActivity": [
                {
                    "ts": a.event_ts, "sessionId": a.session_id, "seq": a.seq, "type": a.type,
                    "decision": a.decision, "httpStatus": a.http_status, "accountId": a.account_id,
                    "rulesetVersion": a.ruleset_version, "latencyMs": a.latency_ms,
                }
                for a in reversed(audits[-20:])
            ],
            "updatedAt": now_str,
        }

    @router.get("/sessions")
    async def sessions(request: Request) -> list[dict[str, Any]]:
        eng = _engine(request)
        audits = eng.metrics.audit_entries()
        return [_session_summary(s, audits) for s in eng.registry.all_sessions()]

    @router.get("/sessions/{session_id}")
    async def session_detail(session_id: str, request: Request) -> dict[str, Any]:
        eng = _engine(request)
        s = eng.registry.get(session_id)
        if s is None:
            raise HTTPException(status_code=404, detail="Session not found")
        audits = eng.metrics.audit_entries()
        return {
            "summary": _session_summary(s, audits),
            "events": [_audit_to_event_record(a) for a in audits if a.session_id == session_id],
            "ledger": _session_ledger(s, audits),
            "ruleset": _session_ruleset(s),
        }

    @router.get("/events")
    async def events(
        request: Request,
        session_id: str | None = None,
        type: str | None = None,
        state: str | None = None,
        decision: str | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> dict[str, Any]:
        eng = _engine(request)
        items = list(reversed(eng.metrics.audit_entries()))
        if session_id and session_id != "ALL":
            items = [a for a in items if a.session_id == session_id]
        if type and type != "ALL":
            items = [a for a in items if a.type == type]
        if state and state != "ALL":
            items = [a for a in items if a.processing_state == state]
        if decision and decision != "ALL":
            items = [a for a in items if a.decision == decision]
        if search:
            q = search.lower()
            items = [
                a for a in items
                if q in a.session_id.lower()
                or q in a.type.lower()
                or (a.account_id and q in a.account_id.lower())
                or (a.customer_id and q in a.customer_id.lower())
                or str(a.seq) == q
            ]
        total = len(items)
        start = max(0, (page - 1) * page_size)
        return {
            "items": [_audit_to_event_record(a) for a in items[start : start + page_size]],
            "total": total,
            "page": page,
            "pageSize": page_size,
        }

    @router.get("/events/{session_id}/{seq}")
    async def event_detail(session_id: str, seq: int, request: Request) -> dict[str, Any]:
        eng = _engine(request)
        match = next((a for a in reversed(eng.metrics.audit_entries()) if a.session_id == session_id and a.seq == seq), None)
        if match is None:
            raise HTTPException(status_code=404, detail="Event not found")
        facts = match.response.get("facts") if isinstance(match.response.get("facts"), dict) else None
        amt = int(match.payload.get("amount", 0)) if "amount" in match.payload else 0
        delta = amt if match.type in ("SALARY_CREDIT", "REMITTANCE_IN") else (-amt if match.decision in ("APPROVE", "HOLD") else 0)
        ledger_effect = (
            {
                "accountId": match.account_id,
                "before": match.balance_after - delta,
                "delta": delta,
                "after": match.balance_after,
                "effect": match.decision or "ERROR",
            }
            if match.account_id and match.balance_after is not None
            else None
        )
        return {
            "record": _audit_to_event_record(match),
            "payload": match.payload,
            "response": match.response,
            "factsRead": facts,
            "ruleTrace": None,
            "ledgerEffect": ledger_effect,
            "timing": {
                "eventTs": match.event_ts,
                "receivedAt": match.arrival_time,
                "processingMs": match.latency_ms,
                "outOfOrderWaitMs": None,
            },
        }

    @router.get("/sessions/{session_id}/ruleset")
    async def ruleset(session_id: str, request: Request) -> dict[str, Any]:
        eng = _engine(request)
        s = eng.registry.get(session_id)
        if s is None:
            raise HTTPException(status_code=404, detail="Session not found")
        return _session_ruleset(s)

    @router.get("/sessions/{session_id}/ledger")
    async def ledger(session_id: str, request: Request) -> dict[str, Any]:
        eng = _engine(request)
        s = eng.registry.get(session_id)
        if s is None:
            raise HTTPException(status_code=404, detail="Session not found")
        return _session_ledger(s, eng.metrics.audit_entries())

    @router.get("/diagnostics")
    async def diagnostics(request: Request) -> dict[str, Any]:
        eng = _engine(request)
        snap = eng.metrics.snapshot()
        audits = eng.metrics.audit_entries()
        total = max(1, int(snap["requests_total"]))
        slowest = sorted(audits, key=lambda a: a.latency_ms, reverse=True)[:10]
        return {
            "latencyHistogram": eng.metrics.latency_histogram(),
            "statusDistribution": [{"status": k, "count": v} for k, v in sorted(eng.metrics.status_counts.items())],
            "errorDistribution": [{"code": k, "count": v} for k, v in sorted(snap["errors_by_code"].items())],
            "compileFailures": snap["parse_failures_total"],
            "duplicateRatePct": round(int(snap["duplicates_total"]) * 100.0 / total, 1),
            "outOfOrderRatePct": round(eng.metrics.out_of_order_total * 100.0 / total, 1),
            "staleSeqRatePct": round(int(snap["stale_seq_total"]) * 100.0 / total, 1),
            "activeSessionCount": sum(1 for s in eng.registry.all_sessions() if not s.ended),
            "totalEventsInMemory": len(audits),
            "slowestRequests": [
                {
                    "ts": a.event_ts, "sessionId": a.session_id, "seq": a.seq, "type": a.type,
                    "decision": a.decision, "httpStatus": a.http_status, "accountId": a.account_id,
                    "rulesetVersion": a.ruleset_version, "latencyMs": a.latency_ms,
                }
                for a in slowest
            ],
            "recentLogs": [
                {
                    "ts": a.arrival_time,
                    "level": "WARN" if a.http_status >= 400 else "INFO",
                    "sessionId": a.session_id,
                    "seq": a.seq,
                    "type": a.type,
                    "rulesetVersion": a.ruleset_version,
                    "decision": a.decision,
                    "status": a.http_status,
                    "latencyMs": a.latency_ms,
                    "message": f"Rejected {a.type} seq={a.seq} ({a.http_status} {a.error_code})"
                    if a.error_code
                    else f"Processed {a.type} seq={a.seq} -> {a.decision}",
                }
                for a in reversed(audits[-30:])
            ],
        }

    return router
