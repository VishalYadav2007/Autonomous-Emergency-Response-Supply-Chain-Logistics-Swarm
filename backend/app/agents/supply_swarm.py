"""Multi-Agent Supply Chain Swarm (Supervisor + 5 Specialized Agents).

Agents:
  1. Dispatch & Coordinator Agent (Supervisor/Orchestrator)
  2. Hazard & Weather Agent
  3. Inventory & Supplier Agent
  4. Routing & Fleet Agent
  5. Re-Routing Watchdog Agent (in supply_watchdog.py, re-exported here)
"""
import json
import operator
import time
from collections.abc import Callable
from typing import Annotated, Any, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, StateGraph

from app.agents import supply_prompts as sp
from app.agents.supply_types import SwarmDeps, make_thought, record_thought
from app.agents.supply_watchdog import run_watchdog_sweep
from app.data.karnataka import DISTRICTS
from app.data.supply_chain import ITEM_TYPES

# Re-export for clean imports in callers and tests.
_make_thought = make_thought
__all__ = ["SwarmDeps", "_make_thought", "run_relief_request", "run_watchdog_sweep"]


class SupplySwarmState(TypedDict, total=False):
    request: dict
    hazard_report: dict
    allocations: list[dict]
    route_assignments: list[dict]
    dispatches: list[dict]
    summary_note: str
    agent_log: Annotated[list[dict], operator.add]


def _deps(config: RunnableConfig) -> SwarmDeps:
    return config["configurable"]["deps"]


async def _consult_agent(
    deps: SwarmDeps,
    request_id: str | None,
    agent: str,
    role: str,
    phase: str,
    system: str,
    schema: dict,
    facts: dict,
    validate: Callable[[dict | None], tuple[dict, str, str, dict]],
) -> tuple[dict, dict]:
    prompt = "Operational context:\n" + json.dumps(facts, indent=1, default=str) + "\n\nRespond with JSON."
    completion, _ = await deps.llm.complete(system, prompt, schema)
    raw = completion.data if completion else None
    try:
        output, summary, reasoning, details = validate(raw)
    except (ValueError, TypeError, KeyError, IndexError):
        output, summary, reasoning, details = validate(None)
    thought = make_thought(
        request_id=request_id,
        agent=agent,
        role=role,
        phase=phase,
        summary=summary,
        reasoning=reasoning,
        provider=completion.provider if completion else "rules",
        model=completion.model if completion else None,
        status="done",
        details=details,
    )
    await record_thought(deps, thought)
    return output, thought


# ------------------------------------------------------------ Supervisor entry

async def supervisor_intake(state: SupplySwarmState, config: RunnableConfig) -> dict:
    deps = _deps(config)
    req = state["request"]
    d_name = DISTRICTS[req["district"]]["name"]
    item_label = ITEM_TYPES[req["item_type"]]
    thought = make_thought(
        request_id=req["id"],
        agent="Dispatch & Coordinator Agent",
        role="Supervisor",
        phase="orchestration",
        summary=f"Coordinating {req['quantity']} {item_label} for {d_name} ({req['priority']} priority).",
        reasoning="Delegating hazard check, regional stock lookup, and safe corridor routing to specialized agents.",
        details={"district": req["district"], "item_type": req["item_type"], "quantity": req["quantity"]},
    )
    await record_thought(deps, thought)
    return {"agent_log": [thought]}


# ------------------------------------------------------------ 1. Hazard & Weather Agent

async def hazard_weather_agent(state: SupplySwarmState, config: RunnableConfig) -> dict:
    deps = _deps(config)
    req = state["request"]
    target = req["district"]
    d = DISTRICTS[target]
    blocked_roads = [r for r in deps.world.net.roads.values() if r.blocked]
    touching_blocked = [r.id for r in blocked_roads if r.a == target or r.b == target]
    all_blocked_ids = [r.id for r in blocked_roads]

    facts = {
        "target_district": {"code": target, "name": d["name"], "terrain": d["terrain"]},
        "blocked_roads": [{"id": r.id, "reason": r.reason} for r in blocked_roads],
        "touching_blocked": touching_blocked,
        "priority": req["priority"],
    }

    def validate(raw: dict | None) -> tuple[dict, str, str, dict]:
        default_risk = "high" if touching_blocked else ("moderate" if blocked_roads else "low")
        risk_level = (raw or {}).get("risk_level", default_risk)
        if risk_level not in ("low", "moderate", "high", "critical"):
            risk_level = default_risk
        proposed = [rid for rid in ((raw or {}).get("unsafe_roads") or []) if rid in deps.world.net.roads]
        unsafe = sorted(set(all_blocked_ids) | set(proposed))
        advisory = (raw or {}).get("advisory") or (
            f"{len(all_blocked_ids)} corridor(s) closed across Karnataka; "
            + (
                f"direct approaches blocked at {', '.join(touching_blocked)}."
                if touching_blocked
                else f"approaches to {d['name']} monitored."
            )
        )
        out = {"risk_level": risk_level, "unsafe_roads": unsafe, "advisory": str(advisory)}
        return out, f"Hazard risk {risk_level} near {d['name']}; {len(unsafe)} blocked corridor(s) excluded.", str(advisory), out

    out, thought = await _consult_agent(
        deps,
        req["id"],
        "Hazard & Weather Agent",
        "Weather & Corridor Risk",
        "hazard_scan",
        sp.HAZARD_WEATHER_PROMPT,
        sp.HAZARD_WEATHER_SCHEMA,
        facts,
        validate,
    )
    return {"hazard_report": out, "agent_log": [thought]}


# ------------------------------------------------------------ 2. Inventory & Supplier Agent

def _build_allocations(raw: dict | None, candidates: list[dict], needed: int) -> tuple[list[dict], int]:
    by_id = {c["warehouse_id"]: c for c in candidates}
    allocs: list[dict] = []
    seen: set[str] = set()
    remaining = needed

    for item in (raw or {}).get("allocations") or []:
        if not isinstance(item, dict):
            continue
        wid = str(item.get("warehouse_id") or "")
        if wid not in by_id or wid in seen or remaining <= 0:
            continue
        try:
            want = int(item.get("quantity", 0))
        except (TypeError, ValueError):
            want = 0
        take = min(max(want, 0), by_id[wid]["available"], remaining)
        if take > 0:
            allocs.append({
                "warehouse_id": wid,
                "district": by_id[wid]["district"],
                "name": by_id[wid]["name"],
                "quantity": take,
            })
            seen.add(wid)
            remaining -= take

    for c in candidates:
        if remaining <= 0:
            break
        wid = c["warehouse_id"]
        if wid in seen:
            continue
        take = min(c["available"], remaining)
        if take > 0:
            allocs.append({
                "warehouse_id": wid,
                "district": c["district"],
                "name": c["name"],
                "quantity": take,
            })
            seen.add(wid)
            remaining -= take

    return allocs, remaining


async def inventory_supplier_agent(state: SupplySwarmState, config: RunnableConfig) -> dict:
    deps = _deps(config)
    req = state["request"]
    target, item_type, needed = req["district"], req["item_type"], req["quantity"]
    candidates = deps.world.supply.warehouse_candidates(deps.world.net, target, item_type)

    facts = {
        "target_district": target,
        "item_type": item_type,
        "quantity_needed": needed,
        "warehouses": [
            {k: c[k] for k in ("warehouse_id", "name", "district", "available", "eta_min")}
            for c in candidates
        ],
    }

    def validate(raw: dict | None) -> tuple[dict, str, str, dict]:
        allocs, remaining = _build_allocations(raw, candidates, needed)
        allocated_total = sum(a["quantity"] for a in allocs)
        reasoning = (raw or {}).get("reasoning") or (
            f"Allocated {allocated_total}/{needed} {ITEM_TYPES[item_type]} across {len(allocs)} reachable hub(s)."
            if allocs
            else f"No reachable warehouse has available {ITEM_TYPES[item_type]} for {DISTRICTS[target]['name']}."
        )
        summary = (
            f"Matched {allocated_total}/{needed} units from {', '.join(a['warehouse_id'] for a in allocs)}."
            if allocs
            else "No reachable stock available for reservation."
        )
        return {"allocations": allocs}, summary, str(reasoning), {"allocations": allocs, "shortfall": remaining}

    out, thought = await _consult_agent(
        deps,
        req["id"],
        "Inventory & Supplier Agent",
        "Regional Stock",
        "inventory_match",
        sp.INVENTORY_SUPPLIER_PROMPT,
        sp.INVENTORY_SCHEMA,
        facts,
        validate,
    )
    return {"allocations": out["allocations"], "agent_log": [thought]}


# ------------------------------------------------------------ 3. Routing & Fleet Agent

def _pick_vehicle(wanted: str | None, cands: list[dict], used: set[str]) -> str | None:
    valid_ids = {c["vehicle_id"] for c in cands}
    if wanted and wanted in valid_ids and wanted not in used:
        return wanted
    return next((c["vehicle_id"] for c in cands if c["vehicle_id"] not in used), None)


def _validate_route_assignments(
    raw: dict | None,
    allocs: list[dict],
    route_by_wh: dict[str, dict],
    fleet_by_wh: dict[str, list[dict]],
) -> tuple[dict, str, str, dict]:
    used_vehicles: set[str] = set()
    assignments: list[dict] = []
    proposed_map = {
        str(a["warehouse_id"]): str(a["vehicle_id"])
        for a in (raw or {}).get("assignments") or []
        if isinstance(a, dict) and a.get("warehouse_id") and a.get("vehicle_id")
    }
    for alloc in allocs:
        wid = alloc["warehouse_id"]
        if wid not in route_by_wh:
            continue
        chosen = _pick_vehicle(proposed_map.get(wid), fleet_by_wh.get(wid) or [], used_vehicles)
        if chosen is None:
            continue
        used_vehicles.add(chosen)
        r_info = route_by_wh[wid]
        assignments.append({
            "warehouse_id": wid,
            "warehouse_district": alloc["district"],
            "quantity": alloc["quantity"],
            "vehicle_id": chosen,
            "route": r_info["route"],
            "routing_source": r_info["source"],
        })
    reasoning = (raw or {}).get("reasoning") or (
        f"Assigned {len(assignments)} supply vehicle(s) along hazard-free Karnataka routes."
        if assignments
        else "No available fleet vehicle or safe route found for pending allocations."
    )
    summary = (
        ", ".join(f"{a['vehicle_id']}: {' -> '.join(a['route'].path)} ({a['route'].minutes} min)" for a in assignments)
        if assignments
        else "Fleet/route assignment blocked."
    )
    return (
        {"assignments": assignments},
        summary,
        str(reasoning),
        {"routes": [{"vehicle_id": a["vehicle_id"], "path": a["route"].path, "source": a["routing_source"]} for a in assignments]},
    )


async def routing_fleet_agent(state: SupplySwarmState, config: RunnableConfig) -> dict:
    deps = _deps(config)
    req = state["request"]
    target, item_type = req["district"], req["item_type"]
    allocs = state.get("allocations") or []

    route_by_wh: dict[str, dict] = {}
    fleet_by_wh: dict[str, list[dict]] = {}
    for alloc in allocs:
        wid, wh_dist = alloc["warehouse_id"], alloc["district"]
        comp = await deps.maps.compute_route(deps.world.net, wh_dist, target)
        if comp is None:
            continue
        route_by_wh[wid] = {"route": comp.route, "source": comp.source}
        fleet_by_wh[wid] = deps.world.supply.vehicle_candidates(deps.world.net, wh_dist, item_type)

    facts = {
        "target_district": target,
        "allocations": allocs,
        "safe_routes": {
            wid: {"path": r["route"].path, "km": r["route"].km, "minutes": r["route"].minutes, "source": r["source"]}
            for wid, r in route_by_wh.items()
        },
        "fleet_candidates": {
            wid: [{"vehicle_id": v["vehicle_id"], "kind": v["kind"], "base": v["base"], "hub_eta_min": v["hub_eta_min"]}
                  for v in vs[:4]]
            for wid, vs in fleet_by_wh.items()
        },
    }

    out, thought = await _consult_agent(
        deps,
        req["id"],
        "Routing & Fleet Agent",
        "Fleet & Safe Path",
        "route_fleet",
        sp.ROUTING_FLEET_PROMPT,
        sp.ROUTING_FLEET_SCHEMA,
        facts,
        lambda raw: _validate_route_assignments(raw, allocs, route_by_wh, fleet_by_wh),
    )
    return {"route_assignments": out["assignments"], "agent_log": [thought]}


# ------------------------------------------------------------ 4. Dispatch & Coordinator Agent (Commit)

def _commit_single_assignment(deps: SwarmDeps, req: dict, a: dict, remaining: int, conflicts: list[str]) -> dict | None:
    wid, vid = a["warehouse_id"], a["vehicle_id"]
    target, item_type = req["district"], req["item_type"]
    qty = min(a["quantity"], remaining)

    wh = deps.world.supply.warehouses.get(wid)
    avail = wh.available(item_type) if wh else 0
    if avail <= 0:
        conflicts.append(f"{wid} stock claimed concurrently; skipped")
        return None
    if avail < qty:
        conflicts.append(f"{wid} stock reduced concurrently to {avail}")
        qty = min(avail, remaining)

    veh = deps.world.supply.fleet.get(vid)
    if veh is None or veh.status != "available":
        alt = next(
            (c["vehicle_id"] for c in deps.world.supply.vehicle_candidates(deps.world.net, a["warehouse_district"], item_type)),
            None,
        )
        if alt is None:
            conflicts.append(f"{vid} claimed concurrently and no substitute vehicle free")
            return None
        conflicts.append(f"{vid} claimed concurrently; substituted {alt}")
        vid = alt

    route = deps.world.net.shortest_path(a["warehouse_district"], target)
    if route is None:
        conflicts.append(f"Corridor from {wid} to {target} closed before dispatch")
        return None

    chosen_route = a["route"] if a["route"].path == route.path else route
    disp = deps.world.supply.commit_dispatch(
        request_id=req["id"],
        warehouse_id=wid,
        target_district=target,
        vehicle_id=vid,
        item_type=item_type,
        quantity=qty,
        route=chosen_route,
        routing_source=a["routing_source"],
    )
    return disp.to_dict() if disp is not None else None


def _resolve_req_status(allocated: int, needed: int, committed: list[dict], state: SupplySwarmState) -> str:
    if allocated == needed and committed:
        return "dispatched"
    if allocated > 0:
        return "partial"
    return "blocked" if (state.get("hazard_report", {}).get("unsafe_roads") and not committed) else "unfulfilled"


def _validate_dispatch_note(
    raw: dict | None,
    req_status: str,
    allocated: int,
    needed: int,
    item_type: str,
    target: str,
    committed: list[dict],
    conflicts: list[str],
) -> tuple[dict, str, str, dict]:
    default_note = (
        f"Dispatched {allocated}/{needed} {ITEM_TYPES[item_type]} to {DISTRICTS[target]['name']} via "
        + ", ".join(f"{d['vehicle_id']} from {d['warehouse_id']}" for d in committed)
        if committed
        else f"Could not dispatch {ITEM_TYPES[item_type]} to {DISTRICTS[target]['name']}: no reachable stock/fleet."
    )
    if conflicts:
        default_note += f" Conflicts resolved: {'; '.join(conflicts)}."
    note = str((raw or {}).get("dispatch_note") or default_note)
    return {"dispatch_note": note}, note, note, {"status": req_status, "allocated": allocated, "conflicts": conflicts}


async def dispatch_coordinator_agent(state: SupplySwarmState, config: RunnableConfig) -> dict:
    deps = _deps(config)
    req = state["request"]
    target, item_type, needed = req["district"], req["item_type"], req["quantity"]
    committed: list[dict] = []
    conflicts: list[str] = []

    async with deps.world.lock:
        remaining = needed
        for a in state.get("route_assignments") or []:
            if remaining <= 0:
                break
            disp_dict = _commit_single_assignment(deps, req, a, remaining, conflicts)
            if disp_dict is not None:
                committed.append(disp_dict)
                remaining -= disp_dict["quantity"]

    allocated = sum(d["quantity"] for d in committed)
    unfulfilled = max(0, needed - allocated)
    req_status = _resolve_req_status(allocated, needed, committed, state)

    facts = {
        "request": {"id": req["id"], "district": DISTRICTS[target]["name"], "item": ITEM_TYPES[item_type], "requested": needed},
        "dispatches": committed,
        "allocated": allocated,
        "unfulfilled": unfulfilled,
        "conflicts": conflicts,
    }
    out, thought = await _consult_agent(
        deps,
        req["id"],
        "Dispatch & Coordinator Agent",
        "Supervisor Commit",
        "dispatch_commit",
        sp.DISPATCH_COORDINATOR_PROMPT,
        sp.COORDINATOR_SCHEMA,
        facts,
        lambda raw: _validate_dispatch_note(raw, req_status, allocated, needed, item_type, target, committed, conflicts),
    )

    req["status"] = req_status
    req["allocated_qty"] = allocated
    req["unfulfilled_qty"] = unfulfilled
    req["dispatch_ids"] = [d["id"] for d in committed]
    req["summary_note"] = out["dispatch_note"]
    req["conflicts"] = conflicts
    return {"dispatches": committed, "summary_note": out["dispatch_note"], "agent_log": [thought]}


# ------------------------------------------------------------ Graph

def build_supply_graph():
    g = StateGraph(SupplySwarmState)
    g.add_node("supervisor_intake", supervisor_intake)
    g.add_node("hazard_weather_agent", hazard_weather_agent)
    g.add_node("inventory_supplier_agent", inventory_supplier_agent)
    g.add_node("routing_fleet_agent", routing_fleet_agent)
    g.add_node("dispatch_coordinator_agent", dispatch_coordinator_agent)

    g.set_entry_point("supervisor_intake")
    g.add_edge("supervisor_intake", "hazard_weather_agent")
    g.add_edge("hazard_weather_agent", "inventory_supplier_agent")
    g.add_edge("inventory_supplier_agent", "routing_fleet_agent")
    g.add_edge("routing_fleet_agent", "dispatch_coordinator_agent")
    g.add_edge("dispatch_coordinator_agent", END)
    return g.compile()


supply_graph = build_supply_graph()


async def run_relief_request(req: dict, deps: SwarmDeps) -> dict:
    t0 = time.perf_counter()
    req["status"] = "coordinating"
    deps.world.supply.requests[req["id"]] = req
    await deps.emit("supply.request.started", {"request": req})

    result: dict[str, Any] = await supply_graph.ainvoke(
        {"request": req, "agent_log": []},
        config={"configurable": {"deps": deps}},
    )
    req["agent_log"] = result.get("agent_log", [])
    req["total_ms"] = int((time.perf_counter() - t0) * 1000)
    await deps.emit("supply.request.completed", {"request": req, "dispatches": result.get("dispatches", [])})
    return req
