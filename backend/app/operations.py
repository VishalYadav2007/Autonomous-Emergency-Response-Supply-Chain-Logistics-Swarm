"""Ties the world model, the agent pipeline, storage and live clients together."""
import asyncio
import json
import logging
from datetime import datetime, timezone

from fastapi import WebSocket

from app.agents.pipeline import Deps, run_incident
from app.config import Settings
from app.data.kerala import DISTRICTS, SENSORS
from app.engine import feed, risk
from app.engine.world import World
from app.llm.providers import GeminiProvider, LLMRouter, OllamaProvider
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
            except Exception:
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
        self.hub = Hub()
        self.running = cfg.sim_autostart
        self.readings: dict[str, dict] = {}
        self.active: dict[str, dict] = {}
        self.seq = 0
        self._tasks: list[asyncio.Task] = []

    # ---- lifecycle -----------------------------------------------------
    async def start(self) -> None:
        await self.llm.refresh()
        self.seq = (await self.store.stats())["seq"]
        log.info("LLM providers: %s", self.llm.status())
        self._tasks = [asyncio.create_task(self._sim_loop()), asyncio.create_task(self._tick_loop()),
                       asyncio.create_task(self._llm_probe_loop())]

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()

    # ---- incidents -----------------------------------------------------
    def _new_incident(self, district: str, assessment: risk.Assessment, source: str, **extra) -> dict:
        self.seq += 1
        now = datetime.now(timezone.utc)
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
                                       "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        await self.hub.send("reading", {"reading": self.readings[sensor["id"]]})
        if a.level == "Green":
            return None
        inc = self._new_incident(sensor["district"], a, "sensor",
                                 sensor={"id": sensor["id"], "station": sensor["station"], "type": sensor["type"],
                                         "reading": value, "unit": unit,
                                         "warning": sensor.get("warning"), "danger": sensor.get("danger")})
        return await self.process(inc)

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
            if self.world.tick():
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
            "simulation": {"running": self.running, "interval_s": self.cfg.sim_interval_s},
        }

    async def reset(self) -> None:
        self.world.reset()
        self.readings.clear()
        await self.store.clear()
        self.seq = 0
        await self.hub.send("snapshot", await self.snapshot())
