"""Phase 4 tests: strict validation boundaries, CORS, 413 oversize, sanitized 500s,
concurrent last-unit races, multi-item rollback, and Gemini/Maps/Watchdog fallbacks."""
import asyncio
import os
import tempfile

os.environ.setdefault("DATA_DIR", tempfile.mkdtemp())
os.environ.setdefault("LLM_MODE", "rules")
os.environ.setdefault("SIM_AUTOSTART", "false")

import httpx
import pytest
from fastapi.testclient import TestClient

from app.agents.supply_swarm import SwarmDeps, run_relief_request, run_watchdog_sweep
from app.engine.routing import RoadNetwork
from app.engine.supply_state import Warehouse
from app.engine.world import World
from app.llm.providers import GeminiProvider, LLMRouter, ProviderError
from app.main import app, ops
from app.services.google_maps import GoogleMapsService


async def _noop(_kind: str, _payload: dict) -> None:
    return None


def _req(world: World, district: str = "MYS", item_type: str = "water_kits", quantity: int = 1):
    return {
        "id": world.supply.next_request_id(),
        "created_at": "2026-12-10T10:00:00+00:00",
        "district": district,
        "district_name": district,
        "item_type": item_type,
        "quantity": quantity,
        "priority": "critical",
        "note": "boundary test",
        "requester": "Test",
        "status": "pending",
        "allocated_qty": 0,
        "unfulfilled_qty": quantity,
        "dispatch_ids": [],
        "agent_log": [],
    }


def test_boundary_and_strict_schema_validation():
    with TestClient(app) as client:
        client.post("/api/reset")

        # Boundaries: min and max accepted
        assert client.post("/api/readings", json={"sensor_id": "RG-MYR", "value": 0}).status_code == 201
        assert client.post("/api/readings", json={"sensor_id": "RG-MYR", "value": 1000}).status_code == 201
        assert client.post("/api/supply/requests", json={"district": "BLR", "item_type": "water_kits", "quantity": 1}).status_code == 201
        assert client.post("/api/supply/requests", json={"district": "BLR", "item_type": "food_mres", "quantity": 5000}).status_code == 201

        # min-1, max+1, empty string, wrong enum, extra="forbid"
        assert client.post("/api/readings", json={"sensor_id": "RG-MYR", "value": -0.01}).status_code == 422
        assert client.post("/api/readings", json={"sensor_id": "RG-MYR", "value": 1000.01}).status_code == 422
        assert client.post("/api/readings", json={"sensor_id": "", "value": 1.0}).status_code == 422
        assert client.post("/api/supply/requests", json={"district": "BLR", "item_type": "water_kits", "quantity": 0}).status_code == 422
        assert client.post("/api/supply/requests", json={"district": "BLR", "item_type": "water_kits", "quantity": 5001}).status_code == 422
        assert client.post("/api/supply/requests", json={"district": "", "item_type": "water_kits", "quantity": 5}).status_code == 422
        assert client.post("/api/supply/requests", json={"district": "BLR", "item_type": "water_kits", "quantity": 5, "priority": "ultra"}).status_code == 422
        assert client.post("/api/supply/requests", json={"district": "BLR", "item_type": "water_kits", "quantity": 5, "extra_field": "bad"}).status_code == 422
        assert client.post("/api/incidents", json={"district": "BLR", "hazard": "quake", "level": "Red"}).status_code == 422


def test_cors_blocks_disallowed_origin_and_allows_configured():
    with TestClient(app) as client:
        ok = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
        assert ok.status_code == 200
        assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"

        blocked = client.get("/api/health", headers={"Origin": "https://evil.example.com"})
        assert blocked.status_code == 200
        assert "access-control-allow-origin" not in blocked.headers


def test_oversize_payload_rejected_with_413():
    with TestClient(app) as client:
        huge = {"district": "BLR", "hazard": "flood", "level": "Red", "note": "x" * 70_000}
        resp = client.post("/api/incidents", json=huge)
        assert resp.status_code == 413
        assert resp.json()["error"] == "payload_too_large"


def test_global_exception_handler_leaks_no_traceback(monkeypatch):
    async def boom():
        raise RuntimeError("secret C:/internal/path/key=AIzaSySecret123")

    monkeypatch.setattr(ops, "snapshot", boom)
    with TestClient(app, raise_server_exceptions=False) as client:
        resp = client.get("/api/snapshot")
        assert resp.status_code == 500
        body = resp.json()
        assert body == {"error": "internal_error", "message": "An unexpected internal error occurred."}
        assert "Traceback" not in resp.text
        assert "AIza" not in resp.text


@pytest.mark.asyncio
async def test_concurrent_race_for_last_unit():
    world = World()
    for wid, wh in world.supply.warehouses.items():
        wh.stock["water_kits"] = 1 if wid == "WH-BLR-01" else 0

    class Offline:
        async def complete(self, *_args, **_kwargs):
            return None, ["offline"]

    deps = SwarmDeps(world, Offline(), GoogleMapsService(), _noop)
    r1 = _req(world, district="MYS", item_type="water_kits", quantity=1)
    r2 = _req(world, district="SHM", item_type="water_kits", quantity=1)
    res1, res2 = await asyncio.gather(run_relief_request(r1, deps), run_relief_request(r2, deps))

    allocated = sorted([res1["allocated_qty"], res2["allocated_qty"]])
    assert allocated == [0, 1]
    assert world.supply.warehouses["WH-BLR-01"].available("water_kits") == 0
    assert world.supply.warehouses["WH-BLR-01"].reserved["water_kits"] == 1


def test_multi_item_reservation_rolls_back_on_partial_shortfall():
    wh = Warehouse("WH-TEST", "Test", "BLR", 12.9, 77.5, {"water_kits": 50, "food_mres": 10, "medical_supplies": 5})
    assert wh.reserve_bundle({"water_kits": 20, "food_mres": 10, "medical_supplies": 6}) is False
    # All items must be rolled back completely.
    assert wh.reserved["water_kits"] == 0
    assert wh.reserved["food_mres"] == 0
    assert wh.reserved["medical_supplies"] == 0
    assert wh.reserve_bundle({"water_kits": 20, "food_mres": 10, "medical_supplies": 5}) is True


@pytest.mark.asyncio
async def test_gemini_fallback_on_rate_limit_and_unset_key():
    # Key unset
    unset = GeminiProvider(api_key="", model="gemini-3.5-flash-lite")
    router_unset = LLMRouter([unset], mode="auto")
    await router_unset.refresh()
    comp, _errs = await router_unset.complete("sys", "prompt")
    assert comp is None and router_unset.active == "rules"

    # Rate limit / SDK failure falls back to None (rules) cleanly
    class RateLimitedGemini(GeminiProvider):
        @property
        def configured(self) -> bool:
            return True

        async def ping(self) -> bool:
            return True

        async def complete(self, system: str, prompt: str, schema: dict | None = None):
            raise ProviderError("gemini error (ClientError): 429 RESOURCE_EXHAUSTED")

    router_rl = LLMRouter([RateLimitedGemini("", "gemini-3.5-flash-lite")], mode="auto")
    await router_rl.refresh()
    comp2, errs2 = await router_rl.complete("sys", "prompt")
    assert comp2 is None
    assert len(errs2) == 1 and "429" in errs2[0]


@pytest.mark.asyncio
async def test_google_maps_falls_back_on_http_error():
    net = RoadNetwork()

    def error_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": "rate_limited"})

    svc = GoogleMapsService(api_key="test-key")
    await svc.client.aclose()
    svc.client = httpx.AsyncClient(transport=httpx.MockTransport(error_handler))

    res = await svc.compute_route(net, "BLR", "MYS")
    assert res is not None
    assert res.source == "dijkstra"
    assert res.route.path == ["BLR", "MYS"]
    await svc.close()


@pytest.mark.asyncio
async def test_watchdog_timeout_does_not_crash_supervisor():
    world = World()
    for wid, wh in world.supply.warehouses.items():
        if wid != "WH-BLR-01":
            wh.stock["food_mres"] = 0

    class SlowMaps(GoogleMapsService):
        async def compute_route(self, net: RoadNetwork, origin: str, dest: str):
            raise TimeoutError("Maps API timed out")

    class Offline:
        async def complete(self, *_args, **_kwargs):
            return None, ["offline"]

    deps = SwarmDeps(world, Offline(), GoogleMapsService(), _noop)
    req = _req(world, district="MYS", item_type="food_mres", quantity=50)
    out = await run_relief_request(req, deps)
    assert out["status"] == "dispatched"

    world.close_road("BLR-MYS", "Flooded bridge", "test")
    deps_timeout = SwarmDeps(world, Offline(), SlowMaps(), _noop)
    events = await run_watchdog_sweep(deps_timeout, trigger_reason="Flooded bridge")
    assert len(events) == 1
    assert events[0]["event"] == "rerouted"
    assert "BLR-MYS" not in events[0]["dispatch"]["route_roads"]
