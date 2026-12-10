"""Stage 4: Atomic leaf parser and Keyword Table semantic resolver (Rule Language 1.4-2).

Resolves any atomic English comparison clause into ``Compare(fact, op, value)``:
  * All 49 official ``f.*`` features
  * All 8 built-in facts
  * All 36 ``event.*`` fields
  * Unrecognized subjects (not in the Keyword Table) -> ``__unknown__:<slug>`` (missing, no 422)
"""
from __future__ import annotations

import re
from typing import Any

from ..errors import CompilationError
from ..features.registry import FEATURES
from ..model.rules import Compare
from .normalize import NormalizedText, is_placeholder

# --------------------------------------------------------------------------
# Published enum value mappings (Rule Language 1.7)
# --------------------------------------------------------------------------
_RAILS = ("NPSB", "BEFTN", "RTGS", "INTERNAL")
_SEGMENTS = {
    "student": "STUDENT",
    "salaried": "SALARIED",
    "business": "BUSINESS",
    "elderly": "ELDERLY",
    "expat family": "EXPAT_FAMILY",
    "expat_family": "EXPAT_FAMILY",
    "general": "GENERAL",
}
_AGE_BANDS = ("18-25", "26-35", "36-45", "46-59", "60+")
_ENTRY_MODES = {
    "online": "ONLINE",
    "pos": "POS",
    "point of sale": "POS",
    "point-of-sale": "POS",
}
_EVENT_TYPE_NAMES: tuple[tuple[str, str], ...] = (
    ("salary credit", "SALARY_CREDIT"),
    ("incoming remittance", "REMITTANCE_IN"),
    ("remittance", "REMITTANCE_IN"),
    ("mfs cash-out", "MFS_CASHOUT"),
    ("mfs cashout", "MFS_CASHOUT"),
    ("cash-out", "MFS_CASHOUT"),
    ("card payment", "CARD_TXN"),
    ("bill payment", "BILL_PAY"),
    ("device change", "DEVICE_CHANGE"),
    ("sim swap", "SIM_SWAP"),
    ("password reset", "PASSWORD_RESET"),
    ("beneficiary add", "BENEFICIARY_ADD"),
    ("analyst verdict", "ANALYST_VERDICT"),
    ("transfer", "TRANSFER"),
    ("login", "LOGIN"),
)

_INT_RE = re.compile(r"^-?\d+$")


# --------------------------------------------------------------------------
# Value parsing (strict JSON types per RL 1.4 & 1.7)
# --------------------------------------------------------------------------
def _parse_scalar(raw: str, norm: NormalizedText) -> Any:
    s = raw.strip().rstrip(".,;")
    # Explicit type annotations: "the number 1", "the string __STR_0__", "the boolean true"
    m_num = re.fullmatch(r"the\s+number\s+(-?\d+)", s, re.I)
    if m_num:
        return int(m_num.group(1))
    m_str = re.fullmatch(r"the\s+string\s+(__STR_\d+__)", s, re.I)
    if m_str:
        idx = is_placeholder(m_str.group(1))
        assert idx is not None
        return norm.literal(idx)
    m_bool = re.fullmatch(r"the\s+boolean\s+(true|false)", s, re.I)
    if m_bool:
        return m_bool.group(1).lower() == "true"

    idx = is_placeholder(s)
    if idx is not None:
        return norm.literal(idx)

    low = s.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if low == "null":
        return None
    if _INT_RE.fullmatch(s):
        return int(s)

    # Strip trailing unit words ("50000 Taka", "60 minutes", "10 days")
    m_unit = re.fullmatch(r"(-?\d+)\s+(?:taka|minutes?|days?|times?)", s, re.I)
    if m_unit:
        return int(m_unit.group(1))

    # Published enum words (rails, segments, age bands, entry modes, verdicts, event types)
    up = s.upper()
    if up in _RAILS or up in ("FRAUD", "LEGIT") or up in _AGE_BANDS:
        return up
    if low in _SEGMENTS:
        return _SEGMENTS[low]
    if low in _ENTRY_MODES:
        return _ENTRY_MODES[low]
    for phrase, code in _EVENT_TYPE_NAMES:
        if low in (phrase, f"a {phrase}", f"an {phrase}", code.lower()):
            return code
    if re.fullmatch(r"(?:aged\s+)?60\s+or\s+more", low):
        return "60+"
    m_age = re.fullmatch(r"(?:aged\s+)?(18-25|26-35|36-45|46-59|60\+)", low)
    if m_age:
        return m_age.group(1)

    raise CompilationError(f"cannot parse value token: {raw!r}")


def _parse_value_list(raw: str, norm: NormalizedText) -> list[Any]:
    s = raw.strip().rstrip(".,;")
    if re.search(r"\bempty\s+list\b", s, re.I):
        return []
    # Split on commas and/or " or " / " and "
    parts = [p.strip() for p in re.split(r"\s*,\s*(?:(?:or|and)\s+)?|\s+(?:or|and)\s+", s) if p.strip()]
    if not parts:
        raise CompilationError(f"empty value list without empty-list wording: {raw!r}")
    return [_parse_scalar(p, norm) for p in parts]


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return s[:48] or "fact"


# --------------------------------------------------------------------------
# Feature signature resolver (all 49 f.* features)
# --------------------------------------------------------------------------
_OUTGOING_RE = re.compile(
    r"outgoing\s+payments?|transfers?,\s*mfs\s+cash-?outs?,\s*card\s+payments?\s+or\s+bill\s+payments?",
    re.I,
)
_INC_CURRENT_RE = re.compile(
    r"including\s+(?:this|the\s+current)|current\s+event\s+also\s+counts|also\s+counts\s+if\s+it\s+qualifies|counting\s+this",
    re.I,
)


def _extract_window(low: str) -> int | None:
    m = re.search(r"\b(?:in|over|during|within)\s+the\s+(?:last\s+|past\s+)?(\d+)\s+minutes?\b", low)
    if m:
        return int(m.group(1))
    m = re.search(r"\b(\d+)\s+minutes?\s+before\s+this\b", low)
    if m:
        return int(m.group(1))
    return None


def _resolve_subject(subject: str) -> str:
    """Map a normalized subject phrase to a Keyword Table identifier, or __unknown__:<slug>."""
    low = re.sub(r"\s+", " ", subject).strip().lower()
    # Strip trailing filler like "is" / "was" / "has"
    low = re.sub(r"\b(?:is|was|were|has|have|had)\s*$", "", low).strip()

    # 1. Explicit "minutes since ..." (6 f.* features + 1 built-in)
    if re.search(r"\b(?:minutes?\s+(?:ago|since|that\s+had\s+passed|elapsed)|how\s+long\s+ago|latest\s+earlier\s+event.*to\s+this\s+event)\b", low) or (
        re.search(r"\bsim\s+(?:was\s+swapped|swap)\b", low) and "in the" not in low
    ) or (
        re.search(r"\b(?:password\s+was\s+reset|device\s+was\s+changed)\b", low) and "method" not in low and "new device" not in low
    ):
        if "beneficiar" in low or "added this payee" in low:
            return "counterparty.mins_since_beneficiary_add"
        if "sim" in low:
            return "f.mins_since_sim_swap"
        if "device change" in low or "changed device" in low or "device was changed" in low:
            return "f.mins_since_device_change"
        if "password reset" in low or "reset" in low:
            return "f.mins_since_reset"
        if "fail" in low and "log" in low:
            return "f.mins_since_fail"
        if "log" in low:
            return "f.mins_since_login"
        if _OUTGOING_RE.search(low):
            return "f.mins_since_out"

    # 2. Latest-value features (4)
    if re.search(r"\b(?:latest|last|most\s+recent)\b", low):
        if "memo" in low:
            if "mfs" in low or "cash-out" in low or "cashout" in low or "outgoing" in low:
                return "f.last_out_memo"
            if "transfer" in low:
                return "f.last_memo"
        if "reset" in low and "method" in low:
            return "f.last_reset_method"
        if ("new device" in low or "device after" in low) and "device change" in low:
            return "f.new_device"

    # 3. Windowed features (39)
    win = _extract_window(low)
    if win is not None:
        inc = bool(_INC_CURRENT_RE.search(low))
        is_distinct = bool(re.search(r"\b(?:different|distinct|unique)\b", low))
        is_sum = bool(re.search(r"\b(?:sum|total)\b", low))
        is_max = bool(re.search(r"\b(?:largest|maximum|highest|biggest|max)\b", low))

        # Outgoing payments (4 kinds)
        if _OUTGOING_RE.search(low):
            if is_sum:
                if inc and win == 30:
                    return "f.out_sum_30m_inc"
                if not inc and win in (15, 30, 60, 90):
                    return f"f.out_sum_{win}m"
                return f"__unknown__:{_slug(low)}"
            if not is_distinct and not is_max:
                if win == 60:
                    return "f.out_cnt_60m"
                if win in (10, 15, 20, 25, 30):
                    return f"f.out_count_{win}m"
                return f"__unknown__:{_slug(low)}"

        # Failed logins
        if ("fail" in low and "log" in low) or ("login" in low and "false" in low):
            if "same device" in low or "this device" in low or "from the device" in low or "on the device" in low:
                return "f.dev_fail_30m" if win == 30 else f"__unknown__:{_slug(low)}"
            if win == 25:
                return "f.failed_25m"
            if win in (20, 30, 45, 60):
                return f"f.failed_logins_{win}m"
            return f"__unknown__:{_slug(low)}"

        # Distinct devices / people
        if is_distinct:
            if "agent" in low and ("mfs" in low or "cash-out" in low or "cashout" in low):
                return "f.agents_90m" if win == 90 else f"__unknown__:{_slug(low)}"
            if ("customer" in low or "people" in low or "users" in low) and ("device" in low):
                return "f.dev_people_60m" if win == 60 else f"__unknown__:{_slug(low)}"
            if "device" in low and "log" in low:
                return "f.devices_60m" if win == 60 else f"__unknown__:{_slug(low)}"
            if ("payee" in low or "counterparty" in low or "recipient" in low) and "transfer" in low:
                if win == 15 and inc:
                    return "f.senders_15m"
                if win == 30 and inc:
                    return "f.cp_senders_30m"
                if win == 60:
                    return "f.senders_to_cp_60m" if inc else "f.payers_60m"
                return f"__unknown__:{_slug(low)}"

        # Card features
        if "card" in low:
            if is_max:
                if win == 120 and inc:
                    return "f.card_max_120m"
                if win == 30 and not inc:
                    return "f.card_max_30m"
                return f"__unknown__:{_slug(low)}"
            if re.search(r"\b(?:100|at most 100|100 or less|no more than 100|small)\b", low):
                return "f.small_card_10m" if win == 10 else f"__unknown__:{_slug(low)}"
            card_map = {5: "f.card_cnt_5m", 10: "f.card_count_10m", 15: "f.card_txn_15m", 30: "f.card_30m"}
            return card_map.get(win, f"__unknown__:{_slug(low)}")

        # Device big transfers/cash-outs
        if ("same device" in low or "this device" in low or "of the device" in low) and "10000" in low:
            return "f.dev_big_60m" if win == 60 else f"__unknown__:{_slug(low)}"

        # MFS cash-out features
        if "mfs" in low or "cash-out" in low or "cashout" in low:
            if is_max:
                return "f.cash_max_45m" if win == 45 else f"__unknown__:{_slug(low)}"
            if "same customer" in low or "this customer" in low:
                return "f.cash_count_60m" if win == 60 else f"__unknown__:{_slug(low)}"
            if "same account" in low or "this account" in low:
                return "f.cashouts_10m" if win == 10 else f"__unknown__:{_slug(low)}"
            return f"__unknown__:{_slug(low)}"

        # Bill payments
        if "bill payment" in low or "bills" in low:
            return "f.bills_20m" if win == 20 else f"__unknown__:{_slug(low)}"

        # Transfer sums / maxes
        if "transfer" in low:
            if is_max:
                return "f.tr_max_60m" if win == 60 else f"__unknown__:{_slug(low)}"
            if is_sum:
                if "login" in low and ("customer" in low):
                    return "f.cust_amt_60m" if win == 60 else f"__unknown__:{_slug(low)}"
                if "never paid" in low or "first seen" in low or "new payee" in low or "missing or null" in low:
                    return "f.out_new_sum_90m" if win == 90 else f"__unknown__:{_slug(low)}"
        return f"__unknown__:{_slug(low)}"

    # 4. Built-in facts (8)
    if re.search(r"\b(?:percent(?:age)?|pct)\b.*\bmonthly\b|\bmonthly\s+average\b", low):
        return "txn.amount_pct_of_monthly_avg"
    if re.search(r"\b(?:available\s+balance|account\s+balance|could\s+(?:still\s+)?spend|balance\s+(?:just\s+)?before)\b", low):
        return "account.balance"
    if re.search(r"\b(?:hour\b.*\bdhaka|dhaka\s+(?:clock\s+)?hour|hour\s+of\s+the\s+event|hour\s+when)\b", low):
        return "txn.hour"
    if re.search(r"\b(?:home\s+(?:city|district|location|geo)|is\s+the\s+customer'?s\s+usual)\b", low) and "customer's usual" not in low:
        return "txn.geo_is_home"
    if re.search(r"\b(?:payee\s+is\s+new|whether\s+(?:the\s+|this\s+)?payee\s+is\s+new|never\s+paid\s+before)\b", low):
        return "counterparty.is_new"
    if re.search(r"\b(?:how\s+many\s+days\s+ago|days\s+(?:ago|since).*first\s+paid)\b", low):
        return "counterparty.first_seen_days"
    if re.search(r"\bconfirmed\b.*\bfraud", low):
        return "counterparty.confirmed_fraud"
    if "beneficiar" in low and "minute" in low:
        return "counterparty.mins_since_beneficiary_add"

    # 5. Event fields (all 36 event.* keywords)
    event_field_rules: tuple[tuple[str, str], ...] = (
        (r"\bevent\s+type\b|\btype\s+of\s+(?:the\s+|this\s+)?event\b", "event.type"),
        (r"\baverage\s+monthly\s+outgoing\b|\bmonthly\s+average\s+outgoing\b", "event.customer.avg_monthly_out"),
        (r"\baccount\s+age\b|\bdays\s+since\s+(?:the\s+)?(?:customer'?s\s+)?account\s+was\s+opened\b", "event.customer.account_age_days"),
        (r"\bdays\s+since\s+(?:the\s+)?customer'?s?\s+last\s+activ|\blast\s+active\s+days\b", "event.customer.last_active_days"),
        (r"\bcustomer'?s?\s+(?:usual\s+city|home\s+(?:city|district|geo|location))\b", "event.customer.home_geo"),
        (r"\bcustomer'?s?\s+segment\b|\bsegment\b", "event.customer.segment"),
        (r"\bcustomer'?s?\s+age\s+band\b|\bage\s+band\b", "event.customer.age_band"),
        (r"\bcustomer'?s?\s+(?:id|identifier)\b", "event.customer.id"),
        (r"\bmerchant'?s?\s+categor|\bwhat\s+the\s+merchant\s+sells\b", "event.merchant.category"),
        (r"\bmerchant'?s?\s+country\b", "event.merchant.country"),
        (r"\bmerchant'?s?\s+id\b|\bthe\s+merchant\b", "event.merchant.id"),
        (r"\bentry\s+mode\b|\bhow\s+the\s+card\s+was\s+used\b", "event.entry_mode"),
        (r"\bbiller\s+categor|\bkind\s+of\s+bill\b", "event.biller_category"),
        (r"\b(?:transfer\s+)?rail\b", "event.rail"),
        (r"\bmemo\b", "event.memo"),
        (r"\bpayee'?s?\s+account\b|\bcounterparty'?s?\s+account\b", "event.counterparty.account_id"),
        (r"\bpayee'?s?\s+bank\b|\bcounterparty'?s?\s+bank\b", "event.counterparty.bank"),
        (r"\bpayee'?s?\s+name\b|\bcounterparty'?s?\s+name\b", "event.counterparty.name"),
        (r"\bdate\s+(?:this\s+customer\s+)?first\s+paid\b|\bfirst\s+seen\s+date\b", "event.counterparty.first_seen"),
        (r"\bsaved\s+payee'?s?\s+bank\b|\bbeneficiary'?s?\s+bank\b", "event.beneficiary.bank"),
        (r"\bsaved\s+payee'?s?\s+name\b|\bbeneficiary'?s?\s+name\b", "event.beneficiary.name"),
        (r"\baccount\s+saved\s+as\s+a\s+payee\b|\bbeneficiary'?s?\s+account\b", "event.beneficiary.account_id"),
        (r"\b(?:mfs\s+)?agent\b", "event.agent_id"),
        (r"\bcard\s+(?:id|used)\b|\bthe\s+card\b", "event.card_id"),
        (r"\bremittance\s+came\s+from\b|\bsource\s+country\b", "event.source_country"),
        (r"\bwho\s+paid\s+the\s+salary\b|\bsalary\s+source\b", "event.source"),
        (r"\bwhether\s+the\s+login\s+worked\b|\blogin\s+success\b", "event.success"),
        (r"\bdevice\s+before\s+the\s+change\b|\bold\s+device\b", "event.old_device_id"),
        (r"\bdevice\s+after\s+the\s+change\b|\bnew\s+device\b", "event.new_device_id"),
        (r"\b(?:password\s+)?reset\s+method\b|\bhow\s+the\s+password\s+was\s+reset\b", "event.method"),
        (r"\bdevice\s+(?:id|used)\b|\bthe\s+device\b", "event.device_id"),
        (r"\bwhere\s+this\s+event\s+was\s+made\b|\b(?:event\s+)?location\b|\bcity\s+or\s+district\b|\bgeo\b", "event.geo"),
        (r"\b(?:customer'?s?\s+own\s+)?account\s+id\b|\bthe\s+account\s+id\b", "event.account_id"),
        (r"\bamount\b", "event.amount"),
        (r"\bref(?:erence)?\s+seq\b|\bseq\s+of\s+the\s+earlier\s+event\b", "event.ref_seq"),
        (r"\bverdict\b", "event.verdict"),
    )
    for pat, kw in event_field_rules:
        if re.search(pat, low):
            return kw

    # Anything not in the Keyword Table counts as missing (RL 1.5 & 1.6 #5)
    return f"__unknown__:{_slug(low)}"


# --------------------------------------------------------------------------
# Leaf clause parser
# --------------------------------------------------------------------------
def parse_leaf(clause: str, norm: NormalizedText) -> Compare:
    """Parse one atomic comparison clause into Compare(fact, op, value)."""
    s = clause.strip().rstrip(".,;")
    if not s:
        raise CompilationError("empty leaf clause")
    low = s.lower()

    # 1. Explicit is_missing ("<subj> is missing or null")
    m = re.search(r"\s+is\s+missing(?:\s+or\s+null)?\s*$", s, re.I)
    if m:
        return Compare(_resolve_subject(s[: m.start()]), "is_missing", None)

    # 2. contains_any ("<subj> contains any of these, ignoring case: ...")
    m = re.search(r"\s+contains\s+any\s+of(?:\s+these)?(?:\s*,\s*ignoring\s+case)?\s*:?\s*(.+)$", s, re.I)
    if m:
        vals = _parse_value_list(m.group(1), norm)
        if not all(type(v) is str for v in vals):
            raise CompilationError(f"contains_any requires strings: {s!r}")
        return Compare(_resolve_subject(s[: m.start()]), "contains_any", tuple(vals))

    # 3. in / not_in ("<subj> is one of (these): ..." / "<subj> is none of (these): ...")
    m = re.search(r"\s+(?:is\s+)?(one|none)\s+of(?:\s+these)?\s*:?\s*(.+)$", s, re.I)
    if m:
        op = "in" if m.group(1).lower() == "one" else "not_in"
        vals = _parse_value_list(m.group(2), norm)
        return Compare(_resolve_subject(s[: m.start()]), op, tuple(vals))

    # 4. Published enum shorthands (must run BEFORE generic "60 or more" numeric check!)
    if re.search(r"\b(?:customer\s+is\s+)?aged\s+60\s+or\s+more\b", low):
        return Compare("event.customer.age_band", "eq", "60+")
    m_age = re.search(r"\b(?:customer\s+is\s+)?aged\s+(18-25|26-35|36-45|46-59|60\+)\b", low)
    if m_age:
        return Compare("event.customer.age_band", "eq", m_age.group(1))
    for seg_word, seg_code in _SEGMENTS.items():
        if re.search(rf"\b(?:an?\s+)?{re.escape(seg_word)}\s+customers?\b|\bcustomer\s+is\s+(?:an?\s+)?{re.escape(seg_word)}\b", low):
            return Compare("event.customer.segment", "eq", seg_code)
    m_rail = re.search(r"\b(?:sent\s+(?:by|via|over)|on\s+the)\s+(npsb|beftn|rtgs|internal)\b|\bit'?s\s+an?\s+internal\s+transfer\b", low)
    if m_rail:
        rail = (m_rail.group(1) or "INTERNAL").upper()
        return Compare("event.rail", "eq", rail)
    if re.search(r"\b(?:card\s+payment\s+is\s+|made\s+)?online\b", low) and "entry" not in low and "is one of" not in low:
        return Compare("event.entry_mode", "eq", "ONLINE")
    if re.search(r"\bat\s+a\s+point\s+of\s+sale\b|\bpoint-of-sale\b", low):
        return Compare("event.entry_mode", "eq", "POS")

    # 5. Plain-English boolean predicates (Night 0 & §1.7)
    if re.search(r"\btransfer\s+to\s+a\s+payee\s+(?:they|this\s+customer|the\s+customer)\s+ha(?:ve|s)\s+never\s+paid\s+before\b", low):
        return Compare("counterparty.is_new", "eq", True)
    if re.search(r"\bpayee\s+(?:they|this\s+customer|the\s+customer)\s+ha(?:ve|s)\s+never\s+paid\s+before\b", low) and "sum" not in low and "total" not in low:
        return Compare("counterparty.is_new", "eq", True)
    if re.search(r"\bpayee\s+is\s+new\b", low) and not re.search(r"\bequals?\b|\bis\s+equal\b|\bis\s+not\s+equal\b", low):
        return Compare("counterparty.is_new", "eq", True)
    if re.search(r"\b(?:confirmed\s+(?:this\s+|the\s+)?payee\s+as\s+a\s+fraudster|payee\s+is\s+(?:a\s+)?confirmed\s+fraud(?:ster)?)\b", low) and not re.search(r"\bequals?\b", low):
        return Compare("counterparty.confirmed_fraud", "eq", True)
    if re.search(r"\b(?:location|geo)\s+is\s+(?:not\s+)?(?:the\s+customer'?s|their)\s+home\b", low):
        return Compare("txn.geo_is_home", "eq", " is not " not in low)
    if re.search(r"\b(?:outside|away\s+from)\s+(?:the\s+customer'?s|their)\s+home\b", low):
        return Compare("txn.geo_is_home", "eq", False)

    # 6. Numeric boundary comparisons (RL 1.7 exact boundary phrases)
    # Match both prefix forms ("at least 50000", "more than 5", "no more than 60", "less than 10")
    # and suffix forms ("50000 Taka or more", "60 minutes ago or less", "2 or more times", "1 or more outgoing...")
    num_patterns: tuple[tuple[str, re.Pattern[str]], ...] = (
        ("gte", re.compile(r"\bat\s+least\s+(-?\d+)(?:\s+(?:taka|minutes?(?:\s+ago)?|days?|times?))?\b", re.I)),
        ("gte", re.compile(r"\b(-?\d+)(?:\s+(?:taka|minutes?(?:\s+ago)?|days?|times?))?\s+or\s+more(?:\s+times?)?\b", re.I)),
        ("lte", re.compile(r"\b(?:no\s+more\s+than|at\s+most)\s+(-?\d+)(?:\s+(?:taka|minutes?(?:\s+ago)?|days?|times?))?\b", re.I)),
        ("lte", re.compile(r"\b(-?\d+)(?:\s+(?:taka|minutes?(?:\s+ago)?|days?|times?))?\s+or\s+less(?:\s+times?)?\b", re.I)),
        ("gt", re.compile(r"\b(?:more|greater)\s+than\s+(-?\d+)(?:\s+(?:taka|minutes?(?:\s+ago)?|days?|times?))?\b", re.I)),
        ("lt", re.compile(r"\bless\s+than\s+(-?\d+)(?:\s+(?:taka|minutes?(?:\s+ago)?|days?|times?))?\b", re.I)),
    )
    # Avoid matching filter numbers inside feature descriptions like "at least 10000" (dev_big_60m)
    # or "at most 100" (small_card_10m) by taking the LAST boundary match if multiple appear,
    # EXCEPT when the threshold appears before "in the N minutes" (e.g., "failed to log in 2 or more times in the 45 minutes").
    # Filter phrases are always inside "whose ... is at least 10000 / at most 100".
    cleaned_for_op = re.sub(r"\bwhose\s+[^,]+?(?:at\s+least\s+10000|at\s+most\s+100)\b", lambda m: " " * len(m.group(0)), s, flags=re.I)
    for op, pat in num_patterns:
        m = pat.search(cleaned_for_op)
        if m:
            val = int(m.group(1))
            # Remove the matched comparison span from subject, keeping surrounding context (like "in the 45 minutes")
            subj = (s[: m.start()] + " " + s[m.end() :]).strip()
            return Compare(_resolve_subject(subj), op, val)

    # 7. Explicit neq / eq
    m_neq = re.search(r"\s+(?:is\s+not\s+equal\s+to|is\s+something\s+other\s+than|does\s+not\s+equal)\s+(.+)$", s, re.I)
    if m_neq:
        return Compare(_resolve_subject(s[: m_neq.start()]), "neq", _parse_scalar(m_neq.group(1), norm))

    m_eq = re.search(r"\s+(?:is\s+equal\s+to|equals)\s+(.+)$", s, re.I)
    if m_eq:
        return Compare(_resolve_subject(s[: m_eq.start()]), "eq", _parse_scalar(m_eq.group(1), norm))

    # Plain "is <value>" (e.g., "the event type is card payment", "the merchant's country is \"BD\"")
    m_is = re.search(r"\s+(?:is|was)\s+(.+)$", s, re.I)
    if m_is:
        rhs = m_is.group(1).strip()
        lhs = s[: m_is.start()].strip()
        # Handle "it's a <event_type>" / "this event is a <event_type>"
        if re.fullmatch(r"(?:it|this|this\s+event|the\s+event)", lhs, re.I):
            return Compare("event.type", "eq", _parse_scalar(rhs, norm))
        return Compare(_resolve_subject(lhs), "eq", _parse_scalar(rhs, norm))

    # Handle contractions: "it's a transfer", "it's a card payment"
    m_its = re.fullmatch(r"it's\s+(?:an?\s+)?(.+)", s, re.I)
    if m_its:
        return Compare("event.type", "eq", _parse_scalar(m_its.group(1), norm))

    raise CompilationError(f"cannot parse leaf condition: {clause!r}")


def is_known_fact(name: str) -> bool:
    if name.startswith("__unknown__:"):
        return False
    if name.startswith("f."):
        return name in FEATURES
    return True
