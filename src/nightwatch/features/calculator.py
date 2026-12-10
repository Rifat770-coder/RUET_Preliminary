"""Generic data-driven feature calculator (Rule Language section 1.6)."""
from __future__ import annotations

from typing import Any, Mapping

from ..history.journal import EventHistory, extract_path
from .registry import FEATURES, FeatureDef


def compute_feature(
    fdef: FeatureDef,
    current_event: Mapping[str, Any],
    current_ts_epoch: int,
    history: EventHistory,
) -> Any:
    """Evaluate one FeatureDef against seq-ordered history and the current event."""
    key_val = extract_path(current_event, fdef.key_path)
    if key_val is None:
        # RL 1.6 #3: if the current event has no value at the feature's key, the feature is missing.
        return None

    agg = fdef.agg
    if agg == "latest":
        entry = history.latest_entry(fdef.key_kind, key_val, fdef.event_types, fdef.event_filter)
        if entry is None:
            return None
        return extract_path(entry.event, fdef.value_path)  # type: ignore[arg-type]

    if agg == "mins_since":
        entry = history.latest_entry(fdef.key_kind, key_val, fdef.event_types, fdef.event_filter)
        if entry is None:
            return None
        return (current_ts_epoch - entry.ts_epoch) // 60

    assert fdef.window_min is not None
    lo = current_ts_epoch - fdef.window_min * 60
    hi = current_ts_epoch

    events: list[Mapping[str, Any]] = []
    for entry in history.window_entries(fdef.key_kind, key_val, fdef.event_types, lo, hi):
        if fdef.event_filter is None or fdef.event_filter(entry.event):
            events.append(entry.event)

    if fdef.include_current:
        if current_event.get("type") in fdef.event_types:
            if fdef.event_filter is None or fdef.event_filter(current_event):
                events.append(current_event)

    if not events:
        return fdef.empty_value

    if agg == "count":
        return len(events)

    vpath = fdef.value_path
    assert vpath is not None

    if agg == "sum":
        total = 0
        for ev in events:
            val = extract_path(ev, vpath)
            if type(val) is int:  # strict: bool is not int; events without amount are skipped
                total += val
        return total

    if agg == "max":
        best: int | None = None
        for ev in events:
            val = extract_path(ev, vpath)
            if type(val) is int:
                if best is None or val > best:
                    best = val
        return best  # None (missing) if no qualifying numeric value

    if agg == "distinct":
        # RL 2: "values of different types differ" -> key by (type(val), val)
        seen: set[tuple[type, Any]] = set()
        for ev in events:
            val = extract_path(ev, vpath)
            if val is not None:
                seen.add((type(val), val))
        return len(seen)

    raise ValueError(f"unknown aggregation {agg}")


def compute_feature_by_name(
    name: str,
    current_event: Mapping[str, Any],
    current_ts_epoch: int,
    history: EventHistory,
) -> Any:
    fdef = FEATURES.get(name)
    if fdef is None:
        return None  # undefined feature -> missing (RL 1.6 #5)
    return compute_feature(fdef, current_event, current_ts_epoch, history)
