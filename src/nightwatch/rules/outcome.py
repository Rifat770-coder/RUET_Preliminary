"""Stage 2: Outcome, reason, freeze, and stop/continue extraction (Rule Language 1.7).

Supports both condition-first ("If <cond>, then <outcome>") and outcome-first
("<outcome> when/if <cond>. <stop>") rule phrasings.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..errors import CompilationError
from ..model.rules import Then

_REASON_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("ACCOUNT_TAKEOVER", re.compile(r"\b(?:as\s+(?:an?\s+)?)?account takeover\b", re.I)),
    ("MULE_ACTIVITY", re.compile(r"\b(?:as\s+(?:an?\s+)?)?mule activity\b", re.I)),
    ("SOCIAL_ENGINEERING_SCAM", re.compile(r"\b(?:as\s+(?:an?\s+)?)?social engineering scam\b", re.I)),
    ("CARD_TESTING", re.compile(r"\b(?:as\s+(?:an?\s+)?)?card testing\b", re.I)),
    ("DORMANT_REACTIVATION", re.compile(r"\b(?:as\s+(?:an?\s+)?)?dormant reactivation\b", re.I)),
    ("NONE", re.compile(r"\b(?:with\s+)?no fraud reason\b", re.I)),
)

_STOP_TRUE_RE = re.compile(
    r"(?:(?:,\s*)?(?:and\s+)?(?:once\s+(?:that|it)\s+matches\s*,\s*)?(?:don't|do not)\s+check\s+(?:any\s+)?further\s+rules)",
    re.I,
)
_STOP_FALSE_RE = re.compile(
    r"(?:(?:,\s*)?(?:and\s+)?(?:once\s+(?:that|it)\s+matches\s*,\s*)?(?:keep|continue)\s+checking\s+the\s+rest(?:\s+of\s+the\s+rules)?)",
    re.I,
)
_FREEZE_RE = re.compile(r"\b(?:and\s+)?freeze\s+the\s+account\b", re.I)

# Decision keywords (RL 1.7: "approve", "hold", "decline"; never "block/reject/flag/allow")
_DECISION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("DECLINE", re.compile(r"\bdecline(?:\s+it)?\b", re.I)),
    ("HOLD", re.compile(r"\bhold(?:\s+it)?(?:\s+for\s+the\s+analysts)?\b", re.I)),
    ("APPROVE", re.compile(r"\bapprove(?:\s+it)?\b", re.I)),
)

# Outcome clause start when condition comes first
_COND_FIRST_SPLIT_RE = re.compile(
    r"(?:,\s*then\s+|,\s+|\.\s*(?:then\s+)?|\s+then\s+)(?=(?:approve|hold|decline)\b)",
    re.I,
)
# Outcome-first split: "<outcome> when/if <condition>"
_OUTCOME_FIRST_SPLIT_RE = re.compile(r"\s+(?:when|if)\s+", re.I)


@dataclass(frozen=True)
class SplitRule:
    condition_text: str
    then: Then
    stop: bool


def _parse_outcome_fields(outcome_text: str, stop_text: str) -> tuple[Then, bool]:
    combined = f"{outcome_text} {stop_text}"

    # 1. Decision
    decision: str | None = None
    for name, pat in _DECISION_PATTERNS:
        if pat.search(outcome_text):
            if decision is not None:
                raise CompilationError(f"multiple decisions in outcome: {outcome_text!r}")
            decision = name
    if decision is None:
        raise CompilationError(f"missing decision in outcome: {outcome_text!r}")

    # 2. Reason
    reason: str | None = None
    for name, pat in _REASON_PATTERNS:
        if pat.search(outcome_text):
            if reason is not None:
                raise CompilationError(f"multiple reasons in outcome: {outcome_text!r}")
            reason = name
    if reason is None:
        raise CompilationError(f"missing reason in outcome: {outcome_text!r}")

    # 3. Freeze
    freeze = bool(_FREEZE_RE.search(outcome_text))
    if freeze and decision != "DECLINE":
        raise CompilationError("freeze is only valid on DECLINE rules")

    # 4. Stop / continue (always said per RL 1.2 & 1.7)
    has_stop = bool(_STOP_TRUE_RE.search(combined))
    has_cont = bool(_STOP_FALSE_RE.search(combined))
    if has_stop == has_cont:
        raise CompilationError(f"missing or ambiguous stop clause: {combined!r}")

    return Then(decision=decision, reason=reason, freeze=freeze), has_stop


def _strip_trailing_stop_sentence(text: str) -> tuple[str, str]:
    """If the rule ends with a separate sentence containing the stop clause, split it off."""
    # Look for a period followed by a stop/continue sentence at the end of text
    m = re.search(
        r"\.\s*([^.]+?(?:(?:don't|do not)\s+check\s+(?:any\s+)?further\s+rules|(?:keep|continue)\s+checking\s+the\s+rest[^.]*))\s*\.?\s*$",
        text,
        re.I,
    )
    if m:
        return text[: m.start()].strip(), m.group(1).strip()
    return text.rstrip(".").strip(), ""


def extract_outcome(text: str) -> SplitRule:
    """Split normalized rule text into condition text, Then outcome, and stop flag."""
    body, trailing_stop = _strip_trailing_stop_sentence(text)

    # Case A: Condition-first ("If <cond>, then <outcome>" or "When <cond>, <outcome>")
    lead = re.match(r"^(?:if|when)\s+", body, re.I)
    if lead:
        rest = body[lead.end() :]
        # Find the LAST outcome split point (in case a word like "hold" appeared in condition)
        matches = list(_COND_FIRST_SPLIT_RE.finditer(rest))
        if not matches:
            raise CompilationError(f"cannot locate outcome clause in: {text!r}")
        # Choose the split whose right side contains a valid decision + reason
        for m in reversed(matches):
            cond_part = rest[: m.start()].strip()
            out_part = rest[m.end() :].strip()
            try:
                then, stop = _parse_outcome_fields(out_part, trailing_stop)
                if not cond_part:
                    raise CompilationError("empty condition")
                return SplitRule(condition_text=cond_part, then=then, stop=stop)
            except CompilationError:
                continue
        raise CompilationError(f"invalid outcome clause in: {text!r}")

    # Case B: Outcome-first ("Decline it as ... when <cond>. Once that matches, don't check...")
    m_first = _OUTCOME_FIRST_SPLIT_RE.search(body)
    if m_first:
        out_part = body[: m_first.start()].strip()
        cond_part = body[m_first.end() :].strip()
        # Sometimes the stop clause is appended after a comma/semicolon at the end of cond_part
        if not trailing_stop:
            for pat in (_STOP_TRUE_RE, _STOP_FALSE_RE):
                sm = pat.search(cond_part)
                if sm and sm.end() >= len(cond_part) - 2:
                    trailing_stop = cond_part[sm.start() :].strip()
                    cond_part = cond_part[: sm.start()].rstrip(" ,.;").strip()
                    break
        then, stop = _parse_outcome_fields(out_part, trailing_stop)
        if not cond_part:
            raise CompilationError("empty condition")
        return SplitRule(condition_text=cond_part, then=then, stop=stop)

    raise CompilationError(f"cannot separate condition and outcome in: {text!r}")
