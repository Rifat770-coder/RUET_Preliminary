"""Clean persistence abstraction for sessions (default: in-memory)."""
from __future__ import annotations

from typing import Protocol

from ..session.session import Session


class SessionStore(Protocol):
    def get(self, session_id: str) -> Session | None: ...
    def put_if_absent(self, session: Session) -> bool: ...
    def __len__(self) -> int: ...
