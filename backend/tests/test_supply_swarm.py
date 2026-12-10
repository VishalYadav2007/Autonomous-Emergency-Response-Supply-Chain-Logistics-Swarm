"""Unit and integration tests for the 5-agent supply-chain swarm, Google services, and APIs."""
import asyncio
import os
import tempfile

os.environ.setdefault("DATA_DIR", tempfile.mkdtemp())
os.environ.setdefault("LLM_MODE", "rules")
os.environ.setdefault("SIM_AUTOSTART", "false")

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.agents.supply_swarm import SwarmDeps, run_relief_request, run_watchdog_sweep  # noqa: E402
from app.engine.routing import RoadNetwork  # noqa: E402
from app.engine.world import World  # noqa: E402
from app.llm.providers import Completion, GeminiProvider, ProviderError, _safe_err  # noqa: E402
from app.main import app  # noqa: E402
from app.services.google_maps import GoogleMapsService  # noqa: E402


class OfflineLLM:
    async def complete(self, system, prompt, schema=None):
        return None, ["offline"]


class BadProposalLLM:
    """Proposes invalid warehouse IDs, oversold quantities, and nonexistent vehicles."""

    async def complete(self, system, prompt, schema=None):
        if "Inventory & Supplier Agent" in system:
            return Completion(
                {
                    "allocations": [
                        {"warehouse_id": "WH-FAKE-99", "quantity": 500},
                        {"warehouse_id": "WH-BLR-01", "quantity": 999999},
                    ],
                    "reasoning": "Oversell attempt",
                },
                "test",
                "scripted",
                1,
            ), []
        if "Routing & Fleet Agent" in system:
            return Completion(
                {
                    "assignments": [{"warehouse_id": "WH-BLR-01", "vehicle_id": "TRK-NOPE"}],
                    "reasoning": "Bad truck",
                },
                "test",
                "scripted",
                1,
            ), []
        return None, ["default"]


async def _noop(kind, payload):
    pass


def _make_request(world: World, district="MYS", item_type="water_kits", quantity=100, priority="critical"):
    return {
        "id": world.supply.next_request_id(),
        "created_at": "2026-12-10T09:00:00+00:00",
        "district": district,
        "district_name": district,
        "item_type": item_type,
        "quantity": quantity,
        "priority": priority,
        "note": "Test request",
        "requester": "Test EOC",
        "status": "pending",
        "allocated_qty": 0,
        "unfulfilled_qty": quantity,
        "dispatch_ids": [],
        "agent_log": [],
    }


@pytest.mark.asyncio
async def test_multi_agent_coordination_and_stock_reservation():
    world = World()
    deps = SwarmDeps(world, OfflineLLM(), GoogleMapsService(), _noop)
    req = _make_request(world, district="MGK", item_type="water_kits", quantity=150)

    out = await run_relief_request(req, deps)
    assert out["status"] == "dispatched"
    assert out["allocated_qty"] == 150
    assert out["unfulfilled_qty"] == 0
    assert len(out["dispatch_ids"]) == 1

    agents = [t["agent"] for t in out["agent_log"]]
    assert agents == [
        "Dispatch & Coordinator Agent",
        "Hazard & Weather Agent",
        "Inventory & Supplier Agent",
        "Routing & Fleet Agent",
        "Dispatch & Coordinator Agent",
    ]

    disp = world.supply.dispatches[out["dispatch_ids"][0]]
    wh = world.supply.warehouses[disp.warehouse_id]
    assert wh.reserved["water_kits"] == 150
    assert wh.available("water_kits") == wh.stock["water_kits"] - 150


@pytest.mark.asyncio
async def test_guardrails_prevent_overselling_and_split_across_warehouses():
    world = World()
    # Set WH-MYS-01 to 100 and WH-BLR-01 to 200; request 250 water_kits for MYS.
    for wid, wh in world.supply.warehouses.items():
        wh.stock["water_kits"] = 100 if wid == "WH-MYS-01" else (200 if wid == "WH-BLR-01" else 0)

    deps = SwarmDeps(world, BadProposalLLM(), GoogleMapsService(), _noop)
    req = _make_request(world, district="MYS", item_type="water_kits", quantity=250)
    out = await run_relief_request(req, deps)

    assert out["status"] == "dispatched"
    assert out["allocated_qty"] == 250
    assert len(out["dispatch_ids"]) == 2
    assert world.supply.warehouses["WH-BLR-01"].reserved["water_kits"] == 200
    assert world.supply.warehouses["WH-MYS-01"].reserved["water_kits"] == 50
    for wh in world.supply.warehouses.values():
        assert wh.reserved["water_kits"] <= wh.stock["water_kits"]


@pytest.mark.asyncio
async def test_concurrent_requests_do_not_oversell_or_double_book_vehicles():
    world = World()
    for wid, wh in world.supply.warehouses.items():
        wh.stock["medical_supplies"] = 120 if wid == "WH-BLR-01" else 0
    deps = SwarmDeps(world, OfflineLLM(), GoogleMapsService(), _noop)

    r1 = _make_request(world, district="MYS", item_type="medical_supplies", quantity=100)
    r2 = _make_request(world, district="SHM", item_type="medical_supplies", quantity=100)
    res1, res2 = await asyncio.gather(run_relief_request(r1, deps), run_relief_request(r2, deps))

    total_alloc = res1["allocated_qty"] + res2["allocated_qty"]
    assert total_alloc == 120
    assert world.supply.warehouses["WH-BLR-01"].reserved["medical_supplies"] == 120

    vehicles = [d.vehicle_id for d in world.supply.dispatches.values()]
    assert len(vehicles) == len(set(vehicles))


@pytest.mark.asyncio
async def test_watchdog_reroutes_mid_delivery_and_handles_isolation():
    world = World()
    # Keep stock only in WH-BLR-01 so route to MYS starts via BLR-MYS.
    for wid, wh in world.supply.warehouses.items():
        if wid != "WH-BLR-01":
            wh.stock["food_mres"] = 0
    deps = SwarmDeps(world, OfflineLLM(), GoogleMapsService(), _noop)

    req = _make_request(world, district="MYS", item_type="food_mres", quantity=80)
    out = await run_relief_request(req, deps)
    disp_id = out["dispatch_ids"][0]
    disp = world.supply.dispatches[disp_id]
    assert "BLR-MYS" in disp.route_roads

    # Close BLR-MYS mid-delivery and run Watchdog.
    world.close_road("BLR-MYS", "Bridge submerged", "test")
    events = await run_watchdog_sweep(deps, trigger_reason="Bridge submerged")
    assert len(events) == 1
    assert events[0]["event"] == "rerouted"
    assert disp.status == "rerouted"
    assert disp.reroute_count == 1
    assert "BLR-MYS" not in disp.route_roads
    assert disp.route_path[0] == "BLR" and disp.route_path[-1] == "MYS"
    assert any(t["agent"] == "Re-Routing Watchdog Agent" for t in world.supply.agent_thoughts)

    # Now isolate KRW by closing KRW-UDP mid-delivery.
    world.reset()
    for wid, wh in world.supply.warehouses.items():
        if wid != "WH-MGL-01":
            wh.stock["water_kits"] = 0
    req_krw = _make_request(world, district="KRW", item_type="water_kits", quantity=50)
    out_krw = await run_relief_request(req_krw, deps)
    disp_krw = world.supply.dispatches[out_krw["dispatch_ids"][0]]
    world.close_road("KRW-UDP", "Landslide", "test")
    events_krw = await run_watchdog_sweep(deps, trigger_reason="Coastal landslide")
    assert events_krw[0]["event"] == "blocked"
    assert disp_krw.status == "blocked_no_route"


@pytest.mark.asyncio
async def test_google_maps_routes_caching_and_fallback():
    net = RoadNetwork()

    # Fallback mode when no API key is configured
    svc_fallback = GoogleMapsService(api_key="")
    assert not svc_fallback.configured
    r_fb = await svc_fallback.compute_route(net, "BLR", "MYS")
    assert r_fb is not None and r_fb.source == "dijkstra"
    assert await svc_fallback.search_places("Bengaluru depot") == []
    await svc_fallback.close()

    # Configured mode with mocked HTTP transport verifying caching + bounded eviction
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"routes": [{"distanceMeters": 148500, "duration": "9600s"}]})

    svc = GoogleMapsService(api_key="test-key", max_cache=16)
    await svc.client.aclose()
    svc.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))

    first = await svc.compute_route(net, "BLR", "MYS")
    second = await svc.compute_route(net, "BLR", "MYS")
    assert first is not None and first.source == "google_routes"
    assert first.route.km == 148.5 and first.route.minutes == 160.0
    assert second is not None and second.route.km == 148.5
    assert calls == 1  # second call served from cache

    for idx in range(25):
        svc._put_cache(svc._route_cache, ("A", "B", idx), (0.0, 1.0, 1.0))
    assert len(svc._route_cache) <= 16
    await svc.close()


@pytest.mark.asyncio
async def test_gemini_provider_handles_unconfigured_safely():
    p = GeminiProvider(api_key="", model="gemini-3.5-flash-lite")
    assert not p.configured
    assert await p.ping() is False
    with pytest.raises(ProviderError):
        await p.complete("sys", "prompt")


def test_error_sanitizer_redacts_secrets():
    leaked = RuntimeError("GET https://example.com?key=AIzaSyDummySecretValue123456 failed with AQ.Ab8DummyToken987654321")
    cleaned = _safe_err(leaked)
    assert "AIzaSyDummy" not in cleaned
    assert "AQ.Ab8Dummy" not in cleaned
    assert "[REDACTED]" in cleaned


@pytest.mark.asyncio
async def test_partial_fulfillment_when_stock_insufficient():
    world = World()
    for wid, wh in world.supply.warehouses.items():
        wh.stock["water_kits"] = 40 if wid == "WH-BLR-01" else 0
    deps = SwarmDeps(world, OfflineLLM(), GoogleMapsService(), _noop)

    req = _make_request(world, district="MYS", item_type="water_kits", quantity=100)
    out = await run_relief_request(req, deps)
    assert out["status"] == "partial"
    assert out["allocated_qty"] == 40
    assert out["unfulfilled_qty"] == 60
    assert world.supply.warehouses["WH-BLR-01"].available("water_kits") == 0


@pytest.mark.asyncio
async def test_watchdog_restores_dispatch_when_road_reopens():
    world = World()
    for wid, wh in world.supply.warehouses.items():
        if wid != "WH-MGL-01":
            wh.stock["water_kits"] = 0
    deps = SwarmDeps(world, OfflineLLM(), GoogleMapsService(), _noop)

    req = _make_request(world, district="KRW", item_type="water_kits", quantity=30)
    out = await run_relief_request(req, deps)
    disp = world.supply.dispatches[out["dispatch_ids"][0]]

    world.close_road("KRW-UDP", "Landslide", "test")
    ev_block = await run_watchdog_sweep(deps, trigger_reason="Landslide")
    assert ev_block[0]["event"] == "blocked"
    assert disp.status == "blocked_no_route"

    world.open_road("KRW-UDP")
    ev_restore = await run_watchdog_sweep(deps, trigger_reason="Road reopened")
    assert ev_restore[0]["event"] == "restored"
    assert disp.status == "en_route"


def test_supply_api_end_to_end_and_input_validation():
    with TestClient(app) as client:
        client.post("/api/reset")

        # Input validation checks
        bad_dist = client.post("/api/supply/requests", json={"district": "BAD", "item_type": "water_kits", "quantity": 10})
        assert bad_dist.status_code == 422

        bad_item = client.post("/api/supply/requests", json={"district": "BLR", "item_type": "gold", "quantity": 10})
        assert bad_item.status_code == 422

        bad_qty = client.post("/api/supply/requests", json={"district": "BLR", "item_type": "water_kits", "quantity": 0})
        assert bad_qty.status_code == 422

        bad_path = client.get("/api/supply/requests/../../etc/passwd")
        assert bad_path.status_code in (404, 422)

        # Create valid relief request to MYS (fulfilled from WH-MYS-01 or WH-BLR-01)
        resp = client.post(
            "/api/supply/requests",
            json={
                "district": "MGK",
                "item_type": "water_kits",
                "quantity": 60,
                "priority": "critical",
                "note": "Flooded camp\x00 needs water",
                "requester": "Kodagu EOC",
            },
        )
        assert resp.status_code == 201
        req = resp.json()
        assert req["status"] == "dispatched"
        assert req["allocated_qty"] == 60
        assert "\x00" not in req["note"]

        # Trigger hazard on a road along the path -> Watchdog reroutes
        state = client.get("/api/supply/state").json()
        disp = next(d for d in state["dispatches"] if d["request_id"] == req["id"])
        if disp["route_roads"]:
            road_to_block = disp["route_roads"][0]
            trig = client.post(
                "/api/hazards/trigger",
                json={"district": "MGK", "hazard": "landslide", "level": "Red", "road_id": road_to_block},
            )
            assert trig.status_code == 201
            assert road_to_block in trig.json()["closed_roads"]
            assert len(trig.json()["rerouted"]) >= 1

        bad_hazard_road = client.post(
            "/api/hazards/trigger",
            json={"district": "MGK", "hazard": "landslide", "level": "Red", "road_id": "BAD/ROAD"},
        )
        assert bad_hazard_road.status_code == 422

        health_resp = client.get("/api/health")
        assert health_resp.headers.get("X-Content-Type-Options") == "nosniff"
        assert health_resp.headers.get("X-Frame-Options") == "DENY"
        health = health_resp.json()
        assert health["status"] == "ok"
        assert "google_maps" in health["services"]
