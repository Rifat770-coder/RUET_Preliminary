from __future__ import annotations

import json

import httpx
import pytest

from nightwatch.app import create_app

from conftest import make_transfer


@pytest.fixture
async def client():
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        yield c


async def test_health(client):
    r = await client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


@pytest.mark.parametrize("body,code", [
    (b"", "MALFORMED_JSON"), (b"{", "MALFORMED_JSON"), (b"[1]", "MALFORMED_JSON"),
    (b'{"type":"NOPE"}', "UNKNOWN_TYPE"), (b"{}", "MISSING_FIELD"),
    (b'{"type":"LOGIN"}', "MISSING_FIELD"),
])
async def test_decide_errors_exact(client, body, code):
    r = await client.post("/decide", content=body, headers={"content-type": "application/json"})
    assert r.status_code == 400 and r.json() == {"error": code}


async def test_no_fastapi_422_shape_without_content_type(client):
    r = await client.post("/decide", content=json.dumps(make_transfer() | {"amount": 0}))
    assert r.status_code == 400 and r.json() == {"error": "INVALID_FIELD"}


async def test_unknown_route_is_not_decide(client):
    assert (await client.get("/decide")).status_code == 405
