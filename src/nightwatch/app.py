"""HTTP transport. Reads the RAW body so FastAPI never emits its own 422/validation shape."""
from __future__ import annotations

import logging
from typing import Any, Protocol

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from .admin import build_admin_router
from .engine import Engine as RealEngine
from .errors import ApiError
from .validation.parse import parse_body
from .validation.schema import validate_event

log = logging.getLogger("nightwatch")


class EngineLike(Protocol):
    async def handle(self, event: dict[str, Any]) -> tuple[int, bytes]:
        """Process one validated event. Returns (http_status, exact_json_bytes)."""


def create_app(engine: EngineLike | None = None) -> FastAPI:
    app = FastAPI(title="Night Watch", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.engine = engine or RealEngine()

    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(exc.body(), status_code=exc.status)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse({"error": "HTTP_ERROR"}, status_code=exc.status_code)

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error", exc_info=exc)  # never swallowed silently
        return JSONResponse({"error": "INTERNAL_ERROR"}, status_code=500)

    @app.get("/health")
    async def health() -> JSONResponse:
        return JSONResponse({"status": "ok"})

    @app.post("/decide")
    async def decide(request: Request) -> Response:
        raw = await request.body()
        event = validate_event(parse_body(raw))
        status, body = await request.app.state.engine.handle(event)
        return Response(content=body, status_code=status, media_type="application/json")

    app.include_router(build_admin_router())

    return app


app = create_app()
