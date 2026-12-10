"""Exact HTTP error contract (Problem Statement section 8.4)."""
from __future__ import annotations


class CompilationError(Exception):
    """A ruleset's English could not be turned into rules (engine maps it to 422)."""


class ApiError(Exception):
    """An error that maps to an exact HTTP status and {"error": code} body."""

    def __init__(self, status: int, code: str) -> None:
        super().__init__(f"{status} {code}")
        self.status = status
        self.code = code

    def body(self) -> dict[str, str]:
        return {"error": self.code}


def malformed_json() -> ApiError:
    return ApiError(400, "MALFORMED_JSON")


def missing_field() -> ApiError:
    return ApiError(400, "MISSING_FIELD")


def invalid_field() -> ApiError:
    return ApiError(400, "INVALID_FIELD")


def unknown_type() -> ApiError:
    return ApiError(400, "UNKNOWN_TYPE")


def unknown_session() -> ApiError:
    return ApiError(400, "UNKNOWN_SESSION")


def unknown_account() -> ApiError:
    return ApiError(400, "UNKNOWN_ACCOUNT")


def payload_mismatch() -> ApiError:
    return ApiError(409, "PAYLOAD_MISMATCH")


def stale_seq() -> ApiError:
    return ApiError(409, "STALE_SEQ")


def compilation_failed() -> ApiError:
    return ApiError(422, "COMPILATION_FAILED")
