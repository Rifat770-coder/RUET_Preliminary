"""Seq-ordered event history with per-key, per-type time-indexed lookups.

History holds every valid, non-duplicate event already processed in a night, in
logical ``seq`` order, regardless of decision (Rule Language section 1.6).
Because ``ts`` is strictly increasing with ``seq``, every per-(key, type) list is
sorted by ``ts_epoch`` and supports O(log n + k) inclusive window scans via bisect.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from typing import Any, Iterator, Mapping

from ..validation.schema import parse_ts

# (key_kind, dotted_path) for every join key used by the keyword table
KEY_SPECS: tuple[tuple[str, str], ...] = (
    ("account", "account_id"),
    ("customer", "customer.id"),
    ("card", "card_id"),
    ("device", "device_id"),
    ("payee", "counterparty.account_id"),
)


def extract_path(event: Mapping[str, Any], path: str) -> Any:
    """Resolve a dotted path on an event dict. Missing or null returns None."""
    cur: Any = event
    for part in path.split("."):
        if type(cur) is not dict or part not in cur:
            return None
        cur = cur[part]
    return cur


@dataclass(frozen=True)
class HistoryEntry:
    seq: int
    ts_epoch: int
    type: str
    event: Mapping[str, Any]


class EventHistory:
    def __init__(self) -> None:
        self._entries: list[HistoryEntry] = []
        self._seqs: set[int] = set()
        # (key_kind, type(key_val), key_val) -> {event_type: (ts_list, entry_list)}
        self._idx: dict[tuple[str, type, Any], dict[str, tuple[list[int], list[HistoryEntry]]]] = {}
        # (customer_id, beneficiary_account_id) -> latest BENEFICIARY_ADD ts_epoch
        self._ben_add: dict[tuple[str, str], int] = {}

    def append(self, event: Mapping[str, Any], ts_epoch: int | None = None) -> HistoryEntry:
        seq: int = event["seq"]
        if seq in self._seqs:
            raise ValueError(f"duplicate seq {seq} in history")
        epoch = parse_ts(event["ts"]) if ts_epoch is None else ts_epoch
        etype: str = event["type"]
        entry = HistoryEntry(seq=seq, ts_epoch=epoch, type=etype, event=event)
        self._entries.append(entry)
        self._seqs.add(seq)

        for kind, path in KEY_SPECS:
            val = extract_path(event, path)
            if val is None:
                continue
            bucket_key = (kind, type(val), val)
            by_type = self._idx.get(bucket_key)
            if by_type is None:
                by_type = {}
                self._idx[bucket_key] = by_type
            pair = by_type.get(etype)
            if pair is None:
                by_type[etype] = ([epoch], [entry])
            else:
                pair[0].append(epoch)
                pair[1].append(entry)

        if etype == "BENEFICIARY_ADD":
            cust_id = extract_path(event, "customer.id")
            ben_id = extract_path(event, "beneficiary.account_id")
            if type(cust_id) is str and type(ben_id) is str:
                self._ben_add[(cust_id, ben_id)] = epoch

        return entry

    @property
    def entries(self) -> list[HistoryEntry]:
        return self._entries

    def __len__(self) -> int:
        return len(self._entries)

    def window_entries(
        self,
        key_kind: str,
        key_val: Any,
        event_types: frozenset[str],
        lo_epoch: int,
        hi_epoch: int,
    ) -> Iterator[HistoryEntry]:
        """Yield entries matching key and event_types with ts in [lo_epoch, hi_epoch] inclusive."""
        by_type = self._idx.get((key_kind, type(key_val), key_val))
        if not by_type:
            return
        for etype in event_types:
            pair = by_type.get(etype)
            if pair is None:
                continue
            ts_list, entry_list = pair
            lo = bisect_left(ts_list, lo_epoch)
            hi = bisect_right(ts_list, hi_epoch)
            for i in range(lo, hi):
                yield entry_list[i]

    def latest_entry(
        self,
        key_kind: str,
        key_val: Any,
        event_types: frozenset[str],
        predicate: Any = None,
    ) -> HistoryEntry | None:
        """Return the highest-seq entry matching key, event_types, and optional predicate."""
        by_type = self._idx.get((key_kind, type(key_val), key_val))
        if not by_type:
            return None
        best: HistoryEntry | None = None
        for etype in event_types:
            pair = by_type.get(etype)
            if pair is None:
                continue
            entry_list = pair[1]
            # Scan backwards from tail; first match in this type has the highest seq for this type.
            for i in range(len(entry_list) - 1, -1, -1):
                cand = entry_list[i]
                if best is not None and cand.seq <= best.seq:
                    break
                if predicate is None or predicate(cand.event):
                    best = cand
                    break
        return best

    def latest_beneficiary_add_ts(self, customer_id: str, payee_account_id: str) -> int | None:
        return self._ben_add.get((customer_id, payee_account_id))
