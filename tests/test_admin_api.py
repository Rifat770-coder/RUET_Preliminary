"""Integration tests for read-only /api/admin/* telemetry endpoints."""
from __future__ import annotations

import json

import httpx
import pytest

from nightwatch.app import create_app


@pytest.fixture
async def client():
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        yield c


async def test_admin_endpoints_reflect_live_night0_replay(client, night0):
    # Empty state returns 200 cleanly (never 404)
    assert (await client.get("/api/admin/overview")).status_code == 200
    assert (await client.get("/api/admin/sessions")).json() == []
    assert (await client.get("/api/admin/events")).json()["items"] == []
    assert (await client.get("/api/admin/diagnostics")).status_code == 200

    # Replay Night 0 in seq order via POST /decide
    for d in sorted(night0["deliveries"], key=lambda x: x["event"]["seq"]):
        r = await client.post("/decide", content=json.dumps(d["event"]))
        assert r.status_code == 200

    ov = (await client.get("/api/admin/overview")).json()
    assert ov["eventsProcessed"] == 7
    assert ov["openHolds"] == 1

    sessions = (await client.get("/api/admin/sessions")).json()
    assert len(sessions) == 1 and sessions[0]["sessionId"] == "S-014"

    evs = (await client.get("/api/admin/events?session_id=S-014")).json()
    assert evs["total"] == 7

    detail = (await client.get("/api/admin/events/S-014/6")).json()
    assert detail["record"]["decision"] == "HOLD"
    assert detail["factsRead"]["f.failed_logins_45m"] == 2

    rs = (await client.get("/api/admin/sessions/S-014/ruleset")).json()
    assert rs["version"] == "R-2" and len(rs["rules"]) == 2

    ledger = (await client.get("/api/admin/sessions/S-014/ledger")).json()
    assert ledger["accounts"][0]["availableBalance"] == 65000
    assert ledger["accounts"][0]["reservedAmount"] == 15000
    assert len(ledger["holds"]) == 1 and ledger["holds"][0]["status"] == "OPEN"

    diag = (await client.get("/api/admin/diagnostics")).json()
    assert diag["totalEventsInMemory"] == 7
