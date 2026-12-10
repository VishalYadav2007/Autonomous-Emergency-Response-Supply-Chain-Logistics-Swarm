"""Re-Routing Watchdog Agent for active Karnataka supply dispatches."""
import time
from datetime import UTC, datetime
from typing import Any

from app.agents.supply_types import SwarmDeps, make_thought, record_thought
from app.engine.routing import Route
from app.engine.supply_state import SupplyDispatch


def _blocked_roads_on(deps: SwarmDeps, road_ids: list[str]) -> list[str]:
    return [
        rid for rid in road_ids
        if rid in deps.world.net.roads and deps.world.net.roads[rid].blocked
    ]


def _apply_reroute(
    deps: SwarmDeps,
    disp: SupplyDispatch,
    new_route: Route,
    routing_source: str,
    reason: str,
) -> None:
    disp.reroute_history.append({
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
        "reason": reason,
        "old_path": list(disp.route_path),
        "new_path": list(new_route.path),
        "old_eta_min": disp.eta_min,
        "new_eta_min": new_route.minutes,
    })
    disp.route_path = list(new_route.path)
    disp.route_roads = list(new_route.roads)
    disp.km = new_route.km
    disp.eta_min = max(new_route.minutes, 1.0)
    disp.routing_source = routing_source
    disp.status = "rerouted"
    disp.reroute_count += 1

    now = time.time()
    travel_s = max(disp.eta_min, 2.0) * deps.world.scale
    disp.eta_at = now + travel_s

    veh = deps.world.supply.fleet.get(disp.vehicle_id)
    if veh and veh.dispatch_id == disp.id:
        veh.status = "rerouted"
        veh.busy_until = now + travel_s + (10.0 * deps.world.scale)

    req = deps.world.supply.requests.get(disp.request_id)
    if req and req.get("status") in ("dispatched", "blocked"):
        req["status"] = "rerouted"


def _mark_blocked(deps: SwarmDeps, disp: SupplyDispatch, blocked_roads: list[str], reason: str) -> None:
    disp.status = "blocked_no_route"
    disp.reroute_history.append({
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
        "reason": f"{reason}: blocked {', '.join(blocked_roads)}, no detour available",
        "old_path": list(disp.route_path),
        "new_path": [],
    })
    veh = deps.world.supply.fleet.get(disp.vehicle_id)
    if veh and veh.dispatch_id == disp.id:
        veh.status = "blocked"
    req = deps.world.supply.requests.get(disp.request_id)
    if req:
        req["status"] = "blocked"


def _resolve_detour(deps: SwarmDeps, precomputed: Any, origin: str, dest: str) -> tuple[Route | None, str]:
    if precomputed is not None and not _blocked_roads_on(deps, precomputed.route.roads):
        return precomputed.route, precomputed.source
    fresh = deps.world.net.shortest_path(origin, dest)
    return (fresh, "dijkstra") if fresh is not None else (None, "dijkstra")


async def _emit_watchdog_events(deps: SwarmDeps, events: list[dict]) -> None:
    for ev in events:
        disp = ev["dispatch"]
        blocked_str = ", ".join(ev.get("blocked_roads", []))
        if ev["event"] == "rerouted":
            summary = (
                f"Re-routed {disp['id']} ({disp['vehicle_id']}) via {' -> '.join(disp['route_path'])} "
                f"(ETA {disp['eta_min']} min)."
            )
            reasoning = f"Blocked road(s) {blocked_str} detected mid-delivery; switched to safe corridor."
        elif ev["event"] == "blocked":
            summary = f"Dispatch {disp['id']} ({disp['vehicle_id']}) halted: {disp['target_district']} unreachable."
            reasoning = f"Blocked road(s) {blocked_str} cut off all safe routes."
        else:
            summary = f"Dispatch {disp['id']} corridor reopened; resuming delivery."
            reasoning = "Previously blocked highway is now clear."

        thought = make_thought(
            request_id=disp["request_id"],
            agent="Re-Routing Watchdog Agent",
            role="Live Route Monitor",
            phase="watchdog_reroute",
            summary=summary,
            reasoning=reasoning,
            details={"dispatch_id": disp["id"], "event": ev["event"], "path": disp["route_path"]},
        )
        await record_thought(deps, thought)
        await deps.emit("supply.dispatch.rerouted", {"dispatch": disp, "event": ev["event"]})


def _evaluate_candidate(
    deps: SwarmDeps,
    disp: SupplyDispatch,
    precomputed: Any,
    origin: str,
    dest: str,
    trigger_reason: str,
) -> dict | None:
    if disp.status == "blocked_no_route":
        if not _blocked_roads_on(deps, disp.route_roads):
            disp.status = "rerouted" if disp.reroute_count > 0 else "en_route"
            veh = deps.world.supply.fleet.get(disp.vehicle_id)
            if veh and veh.dispatch_id == disp.id:
                veh.status = disp.status
            return {"dispatch": disp.to_dict(), "event": "restored"}
        route, src = _resolve_detour(deps, precomputed, origin, dest)
        if route is not None:
            _apply_reroute(deps, disp, route, src, trigger_reason)
            return {"dispatch": disp.to_dict(), "event": "rerouted"}
        return None

    still_blocked = _blocked_roads_on(deps, disp.route_roads)
    if not still_blocked:
        return None
    route, src = _resolve_detour(deps, precomputed, origin, dest)
    if route is not None:
        _apply_reroute(deps, disp, route, src, f"{trigger_reason} ({', '.join(still_blocked)} blocked)")
        return {"dispatch": disp.to_dict(), "event": "rerouted", "blocked_roads": still_blocked}
    _mark_blocked(deps, disp, still_blocked, trigger_reason)
    return {"dispatch": disp.to_dict(), "event": "blocked", "blocked_roads": still_blocked}


async def run_watchdog_sweep(deps: SwarmDeps, trigger_reason: str = "Corridor state check") -> list[dict]:
    """Inspect active dispatches; if any route uses a blocked road, re-route immediately."""
    candidates: list[tuple[str, str, str]] = [
        (d.id, d.warehouse_district, d.target_district)
        for d in deps.world.supply.active_dispatches()
        if d.status == "blocked_no_route" or _blocked_roads_on(deps, d.route_roads)
    ]
    if not candidates:
        return []

    precomputed: dict[str, Any] = {}
    for did, origin, dest in candidates:
        try:
            precomputed[did] = await deps.maps.compute_route(deps.world.net, origin, dest)
        except (TimeoutError, OSError, ValueError):
            precomputed[did] = None

    events: list[dict] = []
    async with deps.world.lock:
        for did, origin, dest in candidates:
            disp = deps.world.supply.dispatches.get(did)
            if disp is None or disp.status not in ("en_route", "rerouted", "blocked_no_route"):
                continue
            ev = _evaluate_candidate(deps, disp, precomputed.get(did), origin, dest, trigger_reason)
            if ev is not None:
                events.append(ev)

    if events:
        await _emit_watchdog_events(deps, events)
    return events
