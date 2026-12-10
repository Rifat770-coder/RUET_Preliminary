"""Per-session event sequencer: idempotency, out-of-order buffering, gap timeout, and STALE_SEQ.

Separates arrival order from logical ``seq`` order (Problem Statement sections 6 & 8.4):
  * Duplicate (same seq, same payload) -> exact first response, no reprocessing
  * Mismatch (same seq, different payload) -> 409 PAYLOAD_MISMATCH (even while buffered)
  * Stale (seq < next_seq and never processed) -> 409 STALE_SEQ
  * In-order (seq == next_seq) -> process immediately, then drain contiguous buffered seqs
  * Out-of-order (seq > next_seq) -> buffer up to ``config.gap_timeout_ms`` without blocking
    other sessions or the event loop; skip missing gap slots once deadline expires.
"""
from __future__ import annotations

import asyncio
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from ..errors import payload_mismatch, stale_seq
from ..validation.canonical import payload_hash
from .session import Session, Stored

Processor = Callable[[Session, dict[str, Any]], tuple[int, bytes]]


@dataclass
class Waiter:
    seq: int
    payload_hash: str
    event: dict[str, Any]
    deadline: float
    futures: list[asyncio.Future[tuple[int, bytes]]] = field(default_factory=list)
    sync_events: list[threading.Event] = field(default_factory=list)
    result: tuple[int, bytes] | None = None
    error: BaseException | None = None


def _finish_waiter(w: Waiter, result: tuple[int, bytes] | None = None, error: BaseException | None = None) -> None:
    w.result = result
    w.error = error
    for fut in w.futures:
        if not fut.done():
            if error is not None:
                fut.set_exception(error)
            else:
                assert result is not None
                fut.set_result(result)
    for ev in w.sync_events:
        ev.set()


class Sequencer:
    """Owns the ordering state machine for a single Session (always called under session.lock)."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock

    def check_duplicate_or_stale(self, session: Session, seq: int, phash: str) -> tuple[int, bytes] | None:
        """Return cached response if duplicate, raise 409 on mismatch/stale, or None if new."""
        stored = session.results.get(seq)
        if stored is not None:
            if stored.payload_hash == phash:
                return stored.status, stored.body
            raise payload_mismatch()
        if seq in session.skipped or seq < session.next_seq:
            raise stale_seq()
        return None

    def process_in_order(
        self,
        session: Session,
        p: dict[str, Any],
        processor: Processor,
        loop: asyncio.AbstractEventLoop | None = None,
    ) -> tuple[int, bytes]:
        """Run an in-order event (seq == next_seq) and drain contiguous buffered waiters."""
        res = processor(session, p)
        session.next_seq = p["seq"] + 1
        self._drain(session, processor)
        self._reschedule_timer(session, processor, loop)
        return res

    def _drain(self, session: Session, processor: Processor) -> None:
        while session.next_seq in session.buffer:
            waiter = session.buffer.pop(session.next_seq)
            try:
                res = processor(session, waiter.event)
            except BaseException as exc:
                _finish_waiter(waiter, error=exc)
                raise
            session.next_seq = waiter.seq + 1
            _finish_waiter(waiter, result=res)

    def expire_gaps(
        self,
        session: Session,
        processor: Processor,
        loop: asyncio.AbstractEventLoop | None = None,
    ) -> None:
        """Skip any missing slots blocking waiters whose deadline has passed, then drain."""
        now = self._clock()
        while True:
            expired = [w.seq for w in session.buffer.values() if w.deadline <= now + 1e-6]
            if not expired:
                break
            target = min(expired)
            for s in range(session.next_seq, target):
                if s not in session.results:
                    session.skipped.add(s)
            session.next_seq = target
            self._drain(session, processor)
        self._reschedule_timer(session, processor, loop)

    def _reschedule_timer(
        self,
        session: Session,
        processor: Processor,
        loop: asyncio.AbstractEventLoop | None,
    ) -> None:
        if session.timer_handle is not None:
            session.timer_handle.cancel()
            session.timer_handle = None
        if not session.buffer or loop is None:
            return
        earliest = min(w.deadline for w in session.buffer.values())
        delay = max(0.0, earliest - self._clock())

        def _on_fire() -> None:
            with session.lock:
                session.timer_handle = None
                self.expire_gaps(session, processor, loop)

        session.timer_handle = loop.call_later(delay, _on_fire)

    async def submit_async(
        self,
        session: Session,
        p: dict[str, Any],
        processor: Processor,
    ) -> tuple[int, bytes]:
        seq: int = p["seq"]
        phash = payload_hash(p)
        loop = asyncio.get_running_loop()

        with session.lock:
            cached = self.check_duplicate_or_stale(session, seq, phash)
            if cached is not None:
                return cached

            # Already buffered? Same payload shares the waiter; different payload -> 409
            existing = session.buffer.get(seq)
            if existing is not None:
                if existing.payload_hash != phash:
                    raise payload_mismatch()
                fut: asyncio.Future[tuple[int, bytes]] = loop.create_future()
                existing.futures.append(fut)
            elif seq == session.next_seq:
                return self.process_in_order(session, p, processor, loop)
            else:
                # Out-of-order: buffer with deadline = now + gap_timeout_ms
                timeout_s = session.config.gap_timeout_ms / 1000.0
                fut = loop.create_future()
                waiter = Waiter(seq=seq, payload_hash=phash, event=p, deadline=self._clock() + timeout_s, futures=[fut])
                session.buffer[seq] = waiter
                self._reschedule_timer(session, processor, loop)

        # Await outside the session lock so earlier seqs can acquire it immediately
        return await fut

    def submit_sync(
        self,
        session: Session,
        p: dict[str, Any],
        processor: Processor,
    ) -> tuple[int, bytes]:
        seq: int = p["seq"]
        phash = payload_hash(p)

        with session.lock:
            cached = self.check_duplicate_or_stale(session, seq, phash)
            if cached is not None:
                return cached

            existing = session.buffer.get(seq)
            if existing is not None:
                if existing.payload_hash != phash:
                    raise payload_mismatch()
                ev = threading.Event()
                existing.sync_events.append(ev)
                waiter = existing
            elif seq == session.next_seq:
                return self.process_in_order(session, p, processor, loop=None)
            else:
                timeout_s = session.config.gap_timeout_ms / 1000.0
                ev = threading.Event()
                waiter = Waiter(seq=seq, payload_hash=phash, event=p, deadline=self._clock() + timeout_s, sync_events=[ev])
                session.buffer[seq] = waiter

        # Wait outside session.lock until drained or deadline expires
        remaining = max(0.0, waiter.deadline - self._clock())
        if not ev.wait(timeout=remaining):
            with session.lock:
                self.expire_gaps(session, processor, loop=None)
            ev.wait()
        if waiter.error is not None:
            raise waiter.error
        assert waiter.result is not None
        return waiter.result
