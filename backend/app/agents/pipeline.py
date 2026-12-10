"""Incident pipeline.

    hazard_analyst ──► (Orange/Red) ──► logistics_planner ─┐
          │                         └─► medical_officer ───┤
          └──────► (Green/Yellow) ─────────────────────────┴─► incident_commander

Each agent asks the LLM for a proposal, then the proposal is checked against the
live operational picture. Anything the model gets wrong (unknown unit, camp
over capacity, level lowered below the measured band) is corrected and the
correction is recorded in the trace, so every decision can be audited.
"""
import json
import operator
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Annotated, Any, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, StateGraph

from app.agents import prompts
from app.data.karnataka import DISTRICTS
from app.engine import risk
from app.engine.world import World
from app.llm.providers import LLMRouter

Emit = Callable[[str, dict], Awaitable[None]]


@dataclass
class Deps:
    world: World
    llm: LLMRouter
    emit: Emit


class PipelineState(TypedDict, total=False):
    incident: dict
    level: str
    evacuees: int
    closures: list[str]
    logistics: dict
    medical: dict
    plan: dict
    order: str
    trace: Annotated[list, operator.add]


def _deps(config: RunnableConfig) -> Deps:
    return config["configurable"]["deps"]


async def _consult(deps: Deps, incident_id: str, agent: str, system: str, schema: dict, facts: dict,
                   check: Callable[[dict | None], tuple[dict, list[str]]], use_llm: bool = True) -> dict:
    await deps.emit("incident.step", {"incident_id": incident_id, "step": {"agent": agent, "status": "running"}})
    t0 = time.perf_counter()
    prompt = "Situation:\n" + json.dumps(facts, indent=1) + "\n\nReply with your decision as JSON."
    completion, errors = (await deps.llm.complete(system, prompt, schema)) if use_llm else (None, [])
    raw = completion.data if completion else None
    try:
        output, notes = check(raw)
    except (ValueError, TypeError, KeyError, IndexError) as e:  # malformed proposal: fall back to the rule-based answer
        output, notes = check(None)
        notes.insert(0, f"Proposal rejected ({type(e).__name__}); used rule-based plan")
    step = {
        "agent": agent,
        "status": "done",
        "provider": completion.provider if completion else "rules",
        "model": completion.model if completion else None,
        "latency_ms": completion.latency_ms if completion else int((time.perf_counter() - t0) * 1000),
        "output": output,
        "notes": notes,
        "errors": errors,
    }
    await deps.emit("incident.step", {"incident_id": incident_id, "step": step})
    return step


# ---------------------------------------------------------------- hazard analyst

def _rule_closures(world: World, district: str, hazard: str, level: str) -> list[str]:
    if level != "Red" or hazard not in ("flood", "landslide"):
        return []
    open_roads = [r for r in world.net.roads_touching(district) if not r.blocked]
    if len(open_roads) < 2:
        return []
    if hazard == "landslide":
        ghats = [r for r in open_roads if r.ghat]
        return [ghats[0].id] if ghats else []
    return [min(open_roads, key=lambda r: r.km).id]


def _validate_closures(
    raw: dict | None,
    world: World,
    district: str,
    hazard: str,
    level: str,
    touching: list[Any],
    notes: list[str],
) -> list[str]:
    open_ids = [r.id for r in touching if not r.blocked]
    max_closures = 0 if (risk.LEVEL_RANK[level] < 2 or len(open_ids) < 2) else (2 if level == "Red" and len(open_ids) >= 4 else 1)
    if raw is None:
        return _rule_closures(world, district, hazard, level)
    closures: list[str] = []
    for rid in raw.get("road_closures") or []:
        if rid not in open_ids:
            notes.append(f"Ignored closure {rid}: not an open road at {district}")
        elif len(closures) >= max_closures:
            notes.append(f"Ignored closure {rid}: would cut the district off")
        elif rid not in closures:
            closures.append(rid)
    return closures


def _validate_hazard_proposal(
    raw: dict | None,
    world: World,
    district: str,
    d: dict[str, Any],
    a: dict[str, Any],
    touching: list[Any],
) -> tuple[dict, list[str]]:
    notes: list[str] = []
    rule_level = a["level"]
    level = rule_level
    if raw is not None:
        proposed = str(raw.get("level", "")).capitalize()
        if proposed in risk.LEVELS:
            diff = risk.LEVEL_RANK[proposed] - risk.LEVEL_RANK[rule_level]
            if diff < 0:
                notes.append(f"Kept {rule_level}: analyst proposed {proposed}, below the measured band")
            elif diff > 1:
                level = risk.LEVELS[risk.LEVEL_RANK[rule_level] + 1]
                notes.append(f"Capped escalation at {level} (proposed {proposed})")
            else:
                level = proposed
                if diff == 1:
                    notes.append(f"Escalated {rule_level} to {level} on analyst judgement")

    est = risk.evacuees_estimate(level, int(d["population"]), float(a["score"]))
    evac = est
    if raw is not None and est > 0:
        try:
            proposed_evac = int(raw.get("evacuees", est))
        except (TypeError, ValueError):
            proposed_evac = est
        lo, hi = est // 2, est * 2
        evac = min(max(proposed_evac, lo), hi)
        if evac != proposed_evac:
            notes.append(f"Evacuee estimate {proposed_evac} clamped to {evac} (model range {lo}-{hi})")

    closures = _validate_closures(raw, world, district, a["hazard"], level, touching, notes)
    summary = (raw or {}).get("summary") or (
        f"{level} alert for {a['hazard'].replace('_', ' ')} in {d['name']}: {a['basis']}."
        + (f" About {evac} people need relief camps." if evac else " Monitoring only; no evacuation needed.")
    )
    return {"level": level, "summary": str(summary), "road_closures": closures, "evacuees": evac}, notes


async def hazard_analyst(state: PipelineState, config: RunnableConfig) -> dict:
    deps = _deps(config)
    inc = state["incident"]
    a = inc["assessment"]
    d = DISTRICTS[inc["district"]]
    touching = deps.world.net.roads_touching(inc["district"])
    rule_level = a["level"]

    facts = {
        "observation": inc.get("sensor") or inc.get("report"),
        "rule_assessment": a,
        "district": {"code": inc["district"], "name": d["name"], "terrain": d["terrain"], "population": d["population"]},
        "roads": [{"id": r.id, "to": r.b if r.a == inc["district"] else r.a, "km": r.km,
                   "ghat_road": r.ghat, "already_closed": r.blocked} for r in touching],
        "rule_evacuee_estimate": risk.evacuees_estimate(rule_level, int(d["population"]), float(a["score"])),
    }

    step = await _consult(
        deps,
        inc["id"],
        "Hazard analyst",
        prompts.HAZARD_ANALYST,
        prompts.HAZARD_SCHEMA,
        facts,
        lambda raw: _validate_hazard_proposal(raw, deps.world, inc["district"], d, a, touching),
    )
    out = step["output"]
    for rid in out["road_closures"]:
        deps.world.close_road(rid, f"{a['hazard'].replace('_', ' ')} at {d['name']}", inc["id"])
    return {"level": out["level"], "evacuees": out["evacuees"], "closures": out["road_closures"], "trace": [step]}


def needs_response(state: PipelineState) -> list[str] | str:
    if risk.LEVEL_RANK[state["level"]] >= 2:
        return ["logistics_planner", "medical_officer"]
    return "incident_commander"


# ---------------------------------------------------------------- logistics planner

def _fill_units(chosen: list[str], cands: list[dict], need: int, notes: list[str], label: str) -> list[str]:
    valid = {c["id"] for c in cands}
    out: list[str] = []
    for uid in chosen:
        if uid not in valid:
            notes.append(f"Rejected {uid}: not an available {label}")
        elif uid not in out:
            out.append(uid)
    if len(out) > need:
        notes.append(f"Trimmed {label}s to the {need} required")
        out = out[:need]
    for c in cands:
        if len(out) >= need:
            break
        if c["id"] not in out:
            out.append(c["id"])
            if chosen:
                notes.append(f"Added {c['id']} to reach {need} {label}(s)")
    return out


def _validate_logistics_proposal(
    raw: dict | None,
    shelters: list[dict],
    rescue: list[dict],
    evac: int,
    need_rescue: int,
    kind: str,
) -> tuple[dict, list[str]]:
    notes: list[str] = []
    by_id = {s["id"]: s for s in shelters}
    plan: list[dict] = []
    remaining = evac
    for item in (raw or {}).get("shelters") or []:
        sid = item.get("id") if isinstance(item, dict) else item
        if sid not in by_id:
            notes.append(f"Rejected shelter {sid}: unknown or full")
            continue
        if any(p["id"] == sid for p in plan) or remaining <= 0:
            continue
        want = int(item.get("people", remaining)) if isinstance(item, dict) else remaining
        take = min(max(want, 0), by_id[sid]["free"], remaining)
        if take < want:
            notes.append(f"{sid} limited to {take} people ({by_id[sid]['free']} free places)")
        if take > 0:
            plan.append({"id": sid, "people": take})
            remaining -= take
    for s in shelters:
        if remaining <= 0:
            break
        if any(p["id"] == s["id"] for p in plan):
            continue
        take = min(s["free"], remaining)
        plan.append({"id": s["id"], "people": take})
        remaining -= take
        if raw is not None:
            notes.append(f"Placed {take} more people at {s['id']}")
    if remaining > 0:
        notes.append(f"{remaining} people without a camp place: request state reserve shelters")
    units = _fill_units((raw or {}).get("rescue_units") or [], rescue, need_rescue, notes, "rescue unit")
    reasoning = (raw or {}).get("reasoning") or (
        f"Nearest camps with free places, then nearest {kind.replace('_', ' ')} units by travel time."
    )
    return {"shelters": plan, "rescue_units": units, "unhoused": max(remaining, 0), "reasoning": str(reasoning)}, notes


async def logistics_planner(state: PipelineState, config: RunnableConfig) -> dict:
    deps = _deps(config)
    inc = state["incident"]
    level, evac = state["level"], state["evacuees"]
    kind = risk.rescue_unit_type(inc["assessment"]["hazard"])
    need_rescue = 2 if level == "Red" else 1
    shelters = [c.to_dict() for c in deps.world.shelter_candidates(inc["district"], evac)]
    rescue = [c.to_dict() for c in deps.world.unit_candidates(kind, inc["district"])]

    facts = {
        "incident": {"district": inc["district"], "hazard": inc["assessment"]["hazard"], "level": level, "evacuees": evac},
        "shelter_candidates": [{k: s[k] for k in ("id", "name", "district", "free", "eta_min")} for s in shelters],
        "rescue_candidates": [{k: r[k] for k in ("id", "district", "eta_min")} for r in rescue],
        "rescue_units_required": need_rescue,
    }
    step = await _consult(
        deps,
        inc["id"],
        "Logistics planner",
        prompts.LOGISTICS_PLANNER,
        prompts.LOGISTICS_SCHEMA,
        facts,
        lambda raw: _validate_logistics_proposal(raw, shelters, rescue, evac, need_rescue, kind),
    )
    return {"logistics": step["output"], "trace": [step]}


# ---------------------------------------------------------------- medical officer

async def medical_officer(state: PipelineState, config: RunnableConfig) -> dict:
    deps = _deps(config)
    inc = state["incident"]
    level = state["level"]
    need = risk.ambulances_needed(level, inc["assessment"]["hazard"])
    cands = [c.to_dict() for c in deps.world.unit_candidates("ambulance", inc["district"], limit=6)]

    facts = {
        "incident": {"district": inc["district"], "hazard": inc["assessment"]["hazard"], "level": level,
                     "evacuees": state["evacuees"]},
        "ambulance_candidates": [{k: c.get(k) for k in ("id", "district", "grade", "eta_min")} for c in cands],
        "ambulances_required": need,
    }

    def check(raw: dict | None) -> tuple[dict, list[str]]:
        notes: list[str] = []
        units = _fill_units((raw or {}).get("ambulances") or [], cands, need, notes, "ambulance")
        if level == "Red" and units:
            grades = {c["id"]: c.get("grade") for c in cands}
            if not any(grades.get(u) == "ALS" for u in units):
                als = next((c["id"] for c in cands if c.get("grade") == "ALS" and c["id"] not in units), None)
                if als:
                    notes.append(f"Swapped {units[-1]} for {als}: Red alert needs an ALS unit")
                    units[-1] = als
        reasoning = (raw or {}).get("reasoning") or "Closest available ambulances by road travel time."
        return {"ambulances": units, "reasoning": str(reasoning)}, notes

    step = await _consult(deps, inc["id"], "Medical officer", prompts.MEDICAL_OFFICER, prompts.MEDICAL_SCHEMA, facts, check)
    return {"medical": step["output"], "trace": [step]}


# ---------------------------------------------------------------- incident commander

def _commit_units(world: World, inc: dict, wanted: list[str], kind: str, conflicts: list[str]) -> list[dict]:
    """Reserve units under the world lock; substitute if another incident took one first."""
    done: list[dict] = []
    for uid in wanted:
        cands = {c.id: c for c in world.unit_candidates(kind, inc["district"], limit=20)}
        pick = cands.get(uid)
        if pick is None:
            alt = next((c for c in cands.values() if c.id not in {d["id"] for d in done}), None)
            if alt is None:
                conflicts.append(f"{uid} no longer available and no substitute in range")
                continue
            conflicts.append(f"{uid} was committed to another incident; sent {alt.id} instead")
            pick = alt
        world.dispatch(pick.id, inc["id"], inc["district"], pick.route.minutes)
        done.append(pick.to_dict())
    return done


def _commit_shelters(world: World, inc: dict, requested: list[dict], conflicts: list[str]) -> list[dict]:
    committed: list[dict] = []
    for s in requested:
        taken = world.admit(s["id"], s["people"])
        if taken < s["people"]:
            conflicts.append(f"{s['id']} filled up; {s['people'] - taken} people re-routed")
            for c in world.shelter_candidates(inc["district"], s["people"] - taken):
                if c.id != s["id"]:
                    extra = world.admit(c.id, s["people"] - taken)
                    committed.append({**c.to_dict(), "people": extra})
                    break
        if taken:
            route = world.net.shortest_path(inc["district"], world.shelters[s["id"]].district)
            committed.append({
                "id": s["id"],
                "name": world.shelters[s["id"]].name,
                "district": world.shelters[s["id"]].district,
                "people": taken,
                "eta_min": route.minutes if route else None,
                "path": route.path if route else [],
            })
    return committed


def _build_dispatch_order(
    raw: dict | None,
    inc: dict,
    d: dict[str, Any],
    level: str,
    dispatching: bool,
    plan: dict[str, Any],
) -> tuple[dict, list[str]]:
    if raw and raw.get("order"):
        return {"order": str(raw["order"])}, []

    def fmt_units(units: list[dict]) -> str:
        return ", ".join(f"{u['id']} ({'on site' if u['eta_min'] < 1 else f'{u['eta_min']:.0f} min'})" for u in units)

    station = (inc.get("sensor") or {}).get("station")
    where = f"at {station}, {d['name']}" if station else f"in {d['name']}"
    parts = [f"{level} {inc['assessment']['hazard'].replace('_', ' ')} alert {where}."]
    if not dispatching:
        parts.append("No units dispatched; district control room to monitor and issue public advisory.")
    else:
        if plan["ambulances"]:
            parts.append(f"Ambulances: {fmt_units(plan['ambulances'])}.")
        if plan["rescue_units"]:
            parts.append(f"Rescue: {fmt_units(plan['rescue_units'])}.")
        if plan["shelters"]:
            parts.append("Evacuate " + "; ".join(f"{s['people']} to {s['name']}" for s in plan["shelters"]) + ".")
        if plan["road_closures"]:
            parts.append(f"Road closed: {', '.join(plan['road_closures'])}.")
    return {"order": " ".join(parts)}, []


async def incident_commander(state: PipelineState, config: RunnableConfig) -> dict:
    deps = _deps(config)
    inc = state["incident"]
    level = state["level"]
    world = deps.world
    d = DISTRICTS[inc["district"]]
    conflicts: list[str] = []
    dispatching = risk.LEVEL_RANK[level] >= 2

    plan: dict[str, Any] = {
        "ambulances": [],
        "rescue_units": [],
        "shelters": [],
        "evacuees": state.get("evacuees", 0),
        "road_closures": state.get("closures", []),
        "conflicts": conflicts,
    }
    if dispatching:
        async with world.lock:
            kind = risk.rescue_unit_type(inc["assessment"]["hazard"])
            plan["ambulances"] = _commit_units(world, inc, state["medical"]["ambulances"], "ambulance", conflicts)
            plan["rescue_units"] = _commit_units(world, inc, state["logistics"]["rescue_units"], kind, conflicts)
            plan["shelters"] = _commit_shelters(world, inc, state["logistics"]["shelters"], conflicts)

    facts = {
        "incident": {"district": d["name"], "level": level, "hazard": inc["assessment"]["hazard"], "observation": inc["assessment"]["basis"]},
        "plan": {
            "ambulances": [{"id": u["id"], "from": u["district"], "eta_min": round(u["eta_min"])} for u in plan["ambulances"]],
            "rescue_units": [{"id": u["id"], "from": u["district"], "eta_min": round(u["eta_min"])} for u in plan["rescue_units"]],
            "shelters": [{"name": s["name"], "people": s["people"], "eta_min": round(s.get("eta_min") or 0)} for s in plan["shelters"]],
            "road_closures": plan["road_closures"],
            "substitutions": conflicts,
        },
    }
    step = await _consult(
        deps,
        inc["id"],
        "Incident commander",
        prompts.INCIDENT_COMMANDER,
        prompts.COMMANDER_SCHEMA,
        facts,
        lambda raw: _build_dispatch_order(raw, inc, d, level, dispatching, plan),
        use_llm=dispatching,
    )
    step["notes"] = conflicts[:] + step["notes"]
    return {"plan": plan, "order": step["output"]["order"], "trace": [step]}


# ---------------------------------------------------------------- graph

def build_graph():
    g = StateGraph(PipelineState)
    g.add_node("hazard_analyst", hazard_analyst)
    g.add_node("logistics_planner", logistics_planner)
    g.add_node("medical_officer", medical_officer)
    g.add_node("incident_commander", incident_commander)
    g.set_entry_point("hazard_analyst")
    g.add_conditional_edges("hazard_analyst", needs_response,
                            ["logistics_planner", "medical_officer", "incident_commander"])
    g.add_edge(["logistics_planner", "medical_officer"], "incident_commander")
    g.add_edge("incident_commander", END)
    return g.compile()


graph = build_graph()


async def run_incident(incident: dict, deps: Deps) -> dict:
    t0 = time.perf_counter()
    result: dict[str, Any] = await graph.ainvoke({"incident": incident, "trace": []},
                                                 config={"configurable": {"deps": deps}})
    plan = result["plan"]
    dispatched = bool(plan["ambulances"] or plan["rescue_units"] or plan["shelters"])
    order_rank = {"Hazard analyst": 0, "Logistics planner": 1, "Medical officer": 2, "Incident commander": 3}
    return {
        **incident,
        "level": result["level"],
        "status": "dispatched" if dispatched else "monitoring",
        "plan": plan,
        "order": result["order"],
        "trace": sorted(result["trace"], key=lambda s: order_rank.get(s["agent"], 9)),
        "total_ms": int((time.perf_counter() - t0) * 1000),
    }
