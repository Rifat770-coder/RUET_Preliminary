"""Stage 1: Safe text normalization and double-quoted literal masking.

Double-quoted strings (memo keywords, categories, Bangla text, etc.) are extracted
before any lower-casing or punctuation normalization so exact case, spacing, and
Unicode content are preserved verbatim (Rule Language section 1.7).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from ..errors import CompilationError

_PLACEHOLDER_RE = re.compile(r"__STR_(\d+)__")


@dataclass(frozen=True)
class NormalizedText:
    text: str
    literals: tuple[str, ...]

    def literal(self, idx: int) -> str:
        return self.literals[idx]


def normalize_and_mask(raw: str) -> NormalizedText:
    """Normalize typography/whitespace while preserving quoted string literals."""
    if not raw or not raw.strip():
        raise CompilationError("empty rule text")

    # NFC normalize the raw text first so quoted strings are also canonical NFC.
    s = unicodedata.normalize("NFC", raw)
    # Normalize typographic quotes/apostrophes/dashes outside quotes carefully:
    # We replace curly double quotes everywhere so quoted literals use ASCII '"'.
    s = s.replace("\u201c", '"').replace("\u201d", '"')

    literals: list[str] = []
    out: list[str] = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == '"':
            j = i + 1
            buf: list[str] = []
            closed = False
            while j < n:
                if s[j] == "\\" and j + 1 < n and s[j + 1] in ('"', "\\"):
                    buf.append(s[j + 1])
                    j += 2
                elif s[j] == '"':
                    closed = True
                    j += 1
                    break
                else:
                    buf.append(s[j])
                    j += 1
            if not closed:
                raise CompilationError("unclosed double quote in rule text")
            idx = len(literals)
            literals.append("".join(buf))
            out.append(f"__STR_{idx}__")
            i = j
        else:
            if ch in ("\u2018", "\u2019"):
                out.append("'")
            elif ch in ("\u2013", "\u2014"):
                out.append("-")
            else:
                out.append(ch)
            i += 1

    cleaned = re.sub(r"\s+", " ", "".join(out)).strip()
    return NormalizedText(cleaned, tuple(literals))


def is_placeholder(token: str) -> int | None:
    m = _PLACEHOLDER_RE.fullmatch(token.strip())
    return int(m.group(1)) if m else None
