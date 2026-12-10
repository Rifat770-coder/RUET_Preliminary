"""Stage 3: Recursive-descent condition group parser (Rule Language 1.3 & 1.7).

Handles:
  * ``it is not the case that ...`` (Not)
  * explicit empty groups ("all/any of an empty list of conditions...")
  * colon-introduced lists ("all of these: ...", "any one of these: ...", "three things come together: ...")
  * ``both ... and ...`` / ``either ... or ...``
  * top-level chained ``... and (on top of both/all of those) ...`` / ``... or ...``
  * respects parentheticals ``(...)`` and quoted-value lists inside ``is one of / contains any of``
"""
from __future__ import annotations

import re

from ..errors import CompilationError
from ..model.rules import All, Any_, Condition, Not
from .normalize import NormalizedText
from .resolver import parse_leaf

_ALL_COLON_RE = re.compile(
    r"^(?:all\s+of\s+(?:these|the\s+following)|both\s+of\s+these|"
    r"(?:all\s+)?(?:two|three|four|five|six|seven|eight|nine|ten|\d+)\s+"
    r"(?:things|conditions)(?:\s+(?:come\s+together|hold|are\s+true|are\s+met))?)\s*:\s*(.+)$",
    re.I,
)
_ANY_COLON_RE = re.compile(
    r"^(?:any\s+(?:one\s+)?of\s+(?:these|the\s+following)|at\s+least\s+one\s+of\s+these|"
    r"either\s+(?:one\s+)?of\s+these(?:\s+two)?)\s*:\s*(.+)$",
    re.I,
)
_NOT_RE = re.compile(r"^it\s+is\s+not\s+the\s+case\s+that\s+(.+)$", re.I)
_EMPTY_ALL_RE = re.compile(r"\ball\s+of\s+an\s+empty\s+list\s+of\s+conditions\b", re.I)
_EMPTY_ANY_RE = re.compile(r"\bany\s+(?:one\s+)?of\s+an\s+empty\s+list\s+of\s+conditions\b", re.I)


def _strip_outer_parens(s: str) -> str:
    s = s.strip()
    while s.startswith("(") and s.endswith(")"):
        depth = 0
        encloses = True
        for i, ch in enumerate(s):
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0 and i < len(s) - 1:
                    encloses = False
                    break
        if encloses and depth == 0:
            s = s[1:-1].strip()
        else:
            break
    return s


def _mask_value_lists(s: str) -> tuple[str, list[str]]:
    """Protect comma/or/and inside leaf value lists ('is one of: ...', 'contains any of: ...').

    Replaces the value-list tail with a single token ``__VLIST_k__`` so condition-level
    splitters never break inside a value list.
    """
    saved: list[str] = []
    # Match value-list introducer followed by scalar items (placeholders, numbers, enums, booleans)
    # stopping before condition-level keywords like ", and ", ", or ", "; ", or end of string.
    val_tok = r"(?:__STR_\d+__|the\s+(?:number|string|boolean)\s+(?:-?\d+|__STR_\d+__|true|false)|-?\d+|true|false|null|[A-Z0-9_+-]{2,})"
    pat = re.compile(
        rf"((?:is\s+)?(?:one|none)\s+of(?:\s+these)?\s*:?\s*|contains\s+any\s+of(?:\s+these)?(?:\s*,\s*ignoring\s+case)?\s*:?\s*)"
        rf"({val_tok}(?:\s*(?:,\s*(?:(?:or|and)\s+)?|\s+(?:or|and)\s+){val_tok})*)",
        re.I,
    )

    def repl(m: re.Match[str]) -> str:
        idx = len(saved)
        saved.append(m.group(2))
        return f"{m.group(1)}__VLIST_{idx}__"

    return pat.sub(repl, s), saved


def _unmask_value_lists(s: str, saved: list[str]) -> str:
    for idx, val in enumerate(saved):
        s = s.replace(f"__VLIST_{idx}__", val)
    return s


def _split_top_level(s: str, mode: str) -> list[str]:
    """Split ``s`` at depth 0 respecting ``(...)`` and nested ``both...and`` / ``either...or``.

    mode:
      * ``"and"``: split on top-level ``, and (?:on top of (?:both|all) of those )?`` or `` and ``
      * ``"or"``: split on top-level ``, or `` or `` or ``
      * ``"list_and"``: split a colon-list of AND items (``; ``, ``, and ``, ``, ``)
      * ``"list_or"``: split a colon-list of OR items (``; ``, ``, or ``, ``, ``)
    """
    parts: list[str] = []
    paren = 0
    # Track open "both" (waits for 1 "and") and "either" (waits for 1 "or")
    pending_both = 0
    pending_either = 0
    n = len(s)
    start = 0
    i = 0

    while i < n:
        ch = s[i]
        if ch == "(":
            paren += 1
            i += 1
            continue
        if ch == ")":
            paren = max(0, paren - 1)
            i += 1
            continue
        if paren > 0:
            i += 1
            continue

        rest = s[i:]

        # Track nested "both " / "either " markers
        m_both = re.match(r"\bboth\s+", rest, re.I)
        if m_both and (i == 0 or not s[i - 1].isalnum()):
            # Don't count "both of those" or "both ends"
            if not re.match(r"both\s+(?:of\s+those|ends)\b", rest, re.I):
                pending_both += 1
                i += m_both.end()
                continue

        m_either = re.match(r"\beither\s+", rest, re.I)
        if m_either and (i == 0 or not s[i - 1].isalnum()):
            if not re.match(r"either\s+(?:one\s+)?of\s+these\b", rest, re.I):
                pending_either += 1
                i += m_either.end()
                continue

        # Check separator matches at depth 0
        if mode == "and":
            m_sep = re.match(
                r"(?:,\s*|\s+)and\s+(?:on\s+top\s+of\s+(?:both|all)\s+of\s+those\s+)?",
                rest,
                re.I,
            )
            if m_sep:
                if pending_both > 0:
                    pending_both -= 1
                    i += m_sep.end()
                    continue
                if pending_either == 0:
                    parts.append(s[start:i].strip())
                    start = i + m_sep.end()
                    i = start
                    continue

        elif mode == "or":
            m_sep = re.match(r"(?:,\s*|\s+)or\s+", rest, re.I)
            if m_sep:
                # Never split inside boundary phrases or noun-phrase pairs
                if re.match(
                    r"(?:,\s*|\s+)or\s+(?:more|less|null|district|mfs\s+cash-?outs?|logins?|transfers?|bill\s+payments?|card\s+payments?)\b",
                    rest,
                    re.I,
                ):
                    i += m_sep.end()
                    continue
                if pending_either > 0:
                    pending_either -= 1
                    i += m_sep.end()
                    continue
                if pending_both == 0:
                    parts.append(s[start:i].strip())
                    start = i + m_sep.end()
                    i = start
                    continue

        elif mode in ("list_and", "list_or"):
            conj = "and" if mode == "list_and" else "or"
            # Semicolon always splits list items at depth 0 when no pending both/either
            if ch == ";" and pending_both == 0 and pending_either == 0:
                parts.append(s[start:i].strip())
                start = i + 1
                i = start
                continue
            # ", and " / ", or " / ", "
            m_sep = re.match(rf",\s*(?:{conj}\s+)?", rest, re.I)
            if m_sep and pending_both == 0 and pending_either == 0:
                # Guard against ", ignoring case"
                if not re.match(r",\s*ignoring\s+case\b", rest, re.I):
                    parts.append(s[start:i].strip())
                    start = i + m_sep.end()
                    i = start
                    continue
            # Consume inner "and"/"or" belonging to pending_both / pending_either
            if pending_both > 0:
                m_inner = re.match(r"\band\s+", rest, re.I)
                if m_inner and (i == 0 or not s[i - 1].isalnum()):
                    pending_both -= 1
                    i += m_inner.end()
                    continue
            if pending_either > 0:
                m_inner = re.match(r"\bor\s+", rest, re.I)
                if m_inner and (i == 0 or not s[i - 1].isalnum()) and not re.match(r"or\s+(?:more|less|null)\b", rest, re.I):
                    pending_either -= 1
                    i += m_inner.end()
                    continue

        i += 1

    tail = s[start:].strip()
    if tail:
        parts.append(tail)
    return [p for p in parts if p]


def parse_condition(raw: str, norm: NormalizedText, depth: int = 0) -> Condition:
    if depth > 6:
        raise CompilationError("condition nesting exceeds maximum allowed depth")

    s = _strip_outer_parens(raw.strip().rstrip("."))
    if not s:
        raise CompilationError("empty condition")

    # 1. Explicit empty groups (RL 1.7)
    if _EMPTY_ALL_RE.search(s):
        return All(())
    if _EMPTY_ANY_RE.search(s):
        return Any_(())

    # 2. Leading "it is not the case that ..."
    m_not = _NOT_RE.match(s)
    if m_not:
        return Not(parse_condition(m_not.group(1), norm, depth + 1))

    # 3. Mask value lists before splitting condition groups
    masked, saved = _mask_value_lists(s)

    # 4. Explicit colon lists ("all of these: ...", "three things come together: ...", "any one of these: ...")
    m_all_c = _ALL_COLON_RE.match(masked)
    if m_all_c:
        items = _split_top_level(m_all_c.group(1), "list_and")
        if not items:
            raise CompilationError(f"empty all-list: {raw!r}")
        return All(tuple(parse_condition(_unmask_value_lists(it, saved), norm, depth + 1) for it in items))

    m_any_c = _ANY_COLON_RE.match(masked)
    if m_any_c:
        items = _split_top_level(m_any_c.group(1), "list_or")
        if not items:
            raise CompilationError(f"empty any-list: {raw!r}")
        return Any_(tuple(parse_condition(_unmask_value_lists(it, saved), norm, depth + 1) for it in items))

    # 5. Top-level "both A and B" / "either A or B"
    if re.match(r"^both\s+", masked, re.I) and not re.match(r"^both\s+(?:of\s+those|ends)\b", masked, re.I):
        inner = re.sub(r"^both\s+", "", masked, count=1, flags=re.I)
        items = _split_top_level(inner, "and")
        if len(items) >= 2:
            return All(tuple(parse_condition(_unmask_value_lists(it, saved), norm, depth + 1) for it in items))

    if re.match(r"^either\s+", masked, re.I) and not re.match(r"^either\s+(?:one\s+)?of\s+these\b", masked, re.I):
        inner = re.sub(r"^either\s+", "", masked, count=1, flags=re.I)
        items = _split_top_level(inner, "or")
        if len(items) >= 2:
            return Any_(tuple(parse_condition(_unmask_value_lists(it, saved), norm, depth + 1) for it in items))

    # 6. Top-level chained AND / OR (RL 1.7 guarantees never an ambiguous bare "A and B or C")
    and_items = _split_top_level(masked, "and")
    if len(and_items) >= 2:
        return All(tuple(parse_condition(_unmask_value_lists(it, saved), norm, depth + 1) for it in and_items))

    or_items = _split_top_level(masked, "or")
    if len(or_items) >= 2:
        return Any_(tuple(parse_condition(_unmask_value_lists(it, saved), norm, depth + 1) for it in or_items))

    # 7. Atomic leaf comparison
    return parse_leaf(s, norm)
