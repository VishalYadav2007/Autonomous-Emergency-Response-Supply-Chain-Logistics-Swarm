"""Ties the world model, the agent pipeline, storage and live clients together."""
import asyncio
import json
import logging
import time
from datetime import UTC, datetime

from fastapi import WebSocket, WebSocketDisconnect

from app.agents.pipeline import Deps, run_incident
from app.agents.supply_swarm import (
    SwarmDeps,
    _make_thought,
    run_relief_request,
    run_watchdog_sweep,
)
from app.config import Settings
from app.data.karnataka import DISTRICTS, SENSORS
from app.engine import feed, risk
from app.engine.world import World
from app.llm.providers import GeminiProvider, LLMRouter, OllamaProvider
from app.services.google_maps import GoogleMapsService
from app.store import IncidentStore

log = logging.getLogger(__name__)


class Hub:
    def __init__(self):
        self.clients: set[WebSocket] = set()

    async def send(self, kind: str, payload: dict) -> None:
        msg = json.dumps({"type": kind, **payload}, default=str)
        for ws in list(self.clients):
            try:
                await ws.send_text(msg)
            except (WebSocketDisconnect, RuntimeError, OSError):
                self.clients.discard(ws)


class Operations:
    def __init__(self, cfg: Settings):
        self.cfg = cfg
        self.world = World(cfg.seconds_per_sim_minute)
        self.store = IncidentStore(cfg.data_dir / "incidents.db")
        self.llm = LLMRouter(
            [GeminiProvider(cfg.gemini_api_key, cfg.gemini_model),
             OllamaProvider(cfg.ollama_url, cfg.ollama_model)],
            mode=cfg.llm_mode,
        )
        self.maps = GoogleMapsService(cfg.google_maps_api_key, cfg.google_routes_timeout_s)
        self.hub = Hub()
        self.running = cfg.sim_autostart
        self.readings: dict[str, dict] = {}
        self.active: dict[str, dict] = {}
        self.seq = 0
        self._tasks: list[asyncio.Task] = []
        self._last_watchdog = 0.0

    def _swarm_deps(self) -> SwarmDeps:
        return SwarmDeps(self.world, self.llm, self.maps, self.hub.send)

    # ---- lifecycle -----------------------------------------------------
    async def start(self) -> None:
        await self.llm.refresh()
        self.seq = (await self.store.stats())["seq"]
        log.info("LLM providers: %s", self.llm.status())
        log.info("Google Maps service: %s", self.maps.status())
        self._tasks = [asyncio.create_task(self._sim_loop()), asyncio.create_task(self._tick_loop()),
                       asyncio.create_task(self._llm_probe_loop())]

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        await self.maps.close()
        await self.llm.close()

    # ---- incidents -----------------------------------------------------
    def _new_incident(self, district: str, assessment: risk.Assessment, source: str, **extra) -> dict:
        self.seq += 1
        now = datetime.now(UTC)
        return {
            "id": f"KL-{now:%m%d}-{self.seq:04d}",
            "created_at": now.isoformat(timespec="seconds"),
            "source": source,
            "district": district,
            "district_name": DISTRICTS[district]["name"],
            "assessment": assessment.to_dict(),
            "level": assessment.level,
            "status": "processing",
            "trace": [],
            **extra,
        }

    async def _emit(self, kind: str, payload: dict) -> None:
        if kind == "incident.step":
            inc = self.active.get(payload["incident_id"])
            if inc is not None:
                steps = [s for s in inc["trace"] if s["agent"] != payload["step"]["agent"]]
                inc["trace"] = steps + [payload["step"]]
        await self.hub.send(kind, payload)

    async def process(self, incident: dict) -> dict:
        self.active[incident["id"]] = incident
        await self.hub.send("incident.started", {"incident": incident})
        try:
            done = await run_incident(incident, Deps(self.world, self.llm, self._emit))
        except Exception as e:
            log.exception("pipeline failed for %s", incident["id"])
            done = {**incident, "status": "failed", "order": f"Pipeline error: {e}", "plan": None}
        finally:
            self.active.pop(incident["id"], None)
        await self.store.save(done)
        await self.hub.send("incident.completed", {"incident": done})
        if (done.get("plan") or {}).get("road_closures"):
            await run_watchdog_sweep(self._swarm_deps(), trigger_reason=f"Incident {done['id']} closed corridor")
        await self.broadcast_world()
        return done

    async def report(self, district: str, hazard: str, level: str, note: str, reporter: str) -> dict:
        a = risk.assess_report(hazard, level, note)
        inc = self._new_incident(district, a, "field_report",
                                 report={"note": note, "reporter": reporter or "Control room", "level": level})
        return await self.process(inc)

    async def observe(self, sensor: dict, value: float) -> dict | None:
        a = feed.assess_sensor(sensor, value)
        unit = "m" if sensor["type"] == "river_gauge" else "mm/24h"
        self.readings[sensor["id"]] = {"sensor": sensor["id"], "value": value, "unit": unit, "level": a.level,
                                       "at": datetime.now(UTC).isoformat(timespec="seconds")}
        await self.hub.send("reading", {"reading": self.readings[sensor["id"]]})
        if a.level == "Green":
            return None
        inc = self._new_incident(sensor["district"], a, "sensor",
                                 sensor={"id": sensor["id"], "station": sensor["station"], "type": sensor["type"],
                                         "reading": value, "unit": unit,
                                         "warning": sensor.get("warning"), "danger": sensor.get("danger")})
        return await self.process(inc)

    # ---- supply chain & hazards ----------------------------------------
    async def request_relief(
        self,
        district: str,
        item_type: str,
        quantity: int,
        priority: str,
        note: str = "",
        requester: str = "",
    ) -> dict:
        now = datetime.now(UTC)
        req = {
            "id": self.world.supply.next_request_id(),
            "created_at": now.isoformat(timespec="seconds"),
            "district": district,
            "district_name": DISTRICTS[district]["name"],
            "item_type": item_type,
            "quantity": quantity,
            "priority": priority,
            "note": note,
            "requester": requester or "District EOC",
            "status": "pending",
            "allocated_qty": 0,
            "unfulfilled_qty": quantity,
            "dispatch_ids": [],
            "agent_log": [],
        }
        done = await run_relief_request(req, self._swarm_deps())
        await self.broadcast_world()
        return done

    async def set_road_status(self, road_id: str, closed: bool, reason: str) -> dict:
        if closed:
            self.world.close_road(road_id, reason, "control_room")
            thought = _make_thought(
                request_id=None,
                agent="Hazard & Weather Agent",
                role="Weather & Corridor Risk",
                phase="corridor_alert",
                summary=f"Corridor {road_id} marked closed ({reason}).",
                reasoning="Notifying Re-Routing Watchdog Agent to inspect active supply convoys.",
                details={"road_id": road_id, "closed": True},
            )
        else:
            self.world.open_road(road_id)
            thought = _make_thought(
                request_id=None,
                agent="Hazard & Weather Agent",
                role="Weather & Corridor Risk",
                phase="corridor_alert",
                summary=f"Corridor {road_id} reopened.",
                reasoning="Corridor cleared for emergency and supply convoys.",
                details={"road_id": road_id, "closed": False},
            )
        self.world.supply.add_thought(thought)
        await self.hub.send("agent.thought", {"thought": thought})
        rerouted = await run_watchdog_sweep(
            self._swarm_deps(),
            trigger_reason=f"Road {road_id} {'closed' if closed else 'reopened'}",
        )
        await self.broadcast_world()
        road_dict = next(r for r in self.world.net.to_list() if r["id"] == road_id)
        return {"road": road_dict, "rerouted": rerouted}

    async def trigger_hazard(
        self,
        district: str,
        hazard: str,
        level: str,
        road_id: str | None = None,
        note: str = "",
    ) -> dict:
        closed_roads: list[str] = []
        if road_id:
            self.world.close_road(road_id, note or f"Simulated {hazard} hazard", "hazard_sim")
            closed_roads.append(road_id)
        else:
            open_touching = [r for r in self.world.net.roads_touching(district) if not r.blocked]
            if len(open_touching) >= 1 and level in ("Orange", "Red"):
                pick = (
                    next((r for r in open_touching if r.ghat), open_touching[0])
                    if hazard == "landslide"
                    else min(open_touching, key=lambda r: r.km)
                )
                self.world.close_road(pick.id, note or f"Simulated {hazard} hazard near {DISTRICTS[district]['name']}", "hazard_sim")
                closed_roads.append(pick.id)

        thought = _make_thought(
            request_id=None,
            agent="Hazard & Weather Agent",
            role="Weather & Corridor Risk",
            phase="hazard_trigger",
            summary=f"Triggered {level} {hazard.replace('_', ' ')} event in {DISTRICTS[district]['name']}"
            + (f"; closed {', '.join(closed_roads)}." if closed_roads else "."),
            reasoning=note or "Simulated Karnataka monsoon hazard trigger evaluated across road corridors.",
            details={"district": district, "hazard": hazard, "level": level, "closed_roads": closed_roads},
        )
        self.world.supply.add_thought(thought)
        await self.hub.send("agent.thought", {"thought": thought})

        rerouted = await run_watchdog_sweep(
            self._swarm_deps(),
            trigger_reason=f"Hazard in {DISTRICTS[district]['name']} ({', '.join(closed_roads) or hazard})",
        )
        inc = await self.report(
            district,
            hazard,
            level,
            note or f"Simulated {hazard.replace('_', ' ')} trigger in {DISTRICTS[district]['name']}",
            "Hazard Simulator",
        )
        await self.broadcast_world()
        return {"incident": inc, "closed_roads": closed_roads, "rerouted": rerouted}

    async def watchdog_check(self) -> list[dict]:
        events = await run_watchdog_sweep(self._swarm_deps(), trigger_reason="Manual watchdog sweep")
        if events:
            await self.broadcast_world()
        return events

    # ---- loops ---------------------------------------------------------
    async def _sim_loop(self) -> None:
        await asyncio.sleep(3)
        while True:
            if self.running:
                sensor, value, _ = feed.next_observation()
                try:
                    await self.observe(sensor, value)
                except Exception:
                    log.exception("simulation step failed")
            await asyncio.sleep(self.cfg.sim_interval_s)

    async def _tick_loop(self) -> None:
        while True:
            await asyncio.sleep(1)
            changed = self.world.tick()
            now = time.monotonic()
            if self.world.supply.active_dispatches() and (now - self._last_watchdog) >= self.cfg.watchdog_interval_s:
                self._last_watchdog = now
                events = await run_watchdog_sweep(self._swarm_deps(), trigger_reason="Periodic watchdog monitor")
                if events:
                    changed = True
            if changed:
                await self.broadcast_world()

    async def _llm_probe_loop(self) -> None:
        while True:
            await asyncio.sleep(30)
            before = self.llm.status()
            await self.llm.refresh()
            if self.llm.status() != before:
                await self.hub.send("llm", {"llm": self.llm.status()})

    # ---- views ---------------------------------------------------------
    async def broadcast_world(self) -> None:
        await self.hub.send("world", {"world": self.world.to_dict()})

    async def snapshot(self) -> dict:
        return {
            "world": self.world.to_dict(),
            "sensors": [{**s, "latest": self.readings.get(s["id"])} for s in SENSORS],
            "incidents": list(self.active.values()) + await self.store.list(limit=40),
            "stats": await self.store.stats(),
            "llm": self.llm.status(),
            "services": {"google_maps": self.maps.status()},
            "simulation": {"running": self.running, "interval_s": self.cfg.sim_interval_s},
        }

    async def reset(self) -> None:
        self.world.reset()
        self.readings.clear()
        await self.store.clear()
        self.seq = 0
        await self.hub.send("snapshot", await self.snapshot())
