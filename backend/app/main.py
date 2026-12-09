import logging
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.config import settings
from app.data.kerala import DISTRICTS, SENSORS
from app.engine.risk import HAZARDS, LEVELS
from app.operations import Operations

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

ops = Operations(settings)


@asynccontextmanager
async def lifespan(_: FastAPI):
    await ops.start()
    yield
    await ops.stop()


app = FastAPI(title="Disaster Response Engine", version="2.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.allowed_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)


class FieldReport(BaseModel):
    district: str = Field(description="District code, e.g. EKM")
    hazard: Literal["flood", "landslide", "heavy_rain"]
    level: Literal["Yellow", "Orange", "Red"]
    note: str = Field(default="", max_length=400)
    reporter: str = Field(default="", max_length=80)


class SensorReading(BaseModel):
    sensor_id: str
    value: float = Field(ge=0, le=1000)


class SimulationControl(BaseModel):
    running: bool


class RoadControl(BaseModel):
    closed: bool
    reason: str = Field(default="Closed by control room", max_length=120)


@app.get("/api/health")
async def health():
    return {"status": "ok", "llm": ops.llm.status(), "simulation": ops.running}


@app.get("/api/snapshot")
async def snapshot():
    return await ops.snapshot()


@app.get("/api/incidents")
async def list_incidents(limit: int = Query(50, ge=1, le=200), district: str | None = None,
                         level: str | None = None):
    return {"incidents": await ops.store.list(limit, district, level)}


@app.get("/api/incidents/{incident_id}")
async def get_incident(incident_id: str):
    inc = ops.active.get(incident_id) or await ops.store.get(incident_id)
    if inc is None:
        raise HTTPException(404, f"No incident {incident_id}")
    return inc


@app.post("/api/incidents", status_code=201)
async def report_incident(body: FieldReport):
    if body.district not in DISTRICTS:
        raise HTTPException(422, f"Unknown district {body.district}")
    return await ops.report(body.district, body.hazard, body.level, body.note.strip(), body.reporter.strip())


@app.post("/api/readings", status_code=201)
async def submit_reading(body: SensorReading):
    sensor = next((s for s in SENSORS if s["id"] == body.sensor_id), None)
    if sensor is None:
        raise HTTPException(422, f"Unknown sensor {body.sensor_id}")
    inc = await ops.observe(sensor, body.value)
    return {"incident": inc, "reading": ops.readings[sensor["id"]]}


@app.post("/api/simulation")
async def control_simulation(body: SimulationControl):
    ops.running = body.running
    await ops.hub.send("simulation", {"simulation": {"running": ops.running, "interval_s": settings.sim_interval_s}})
    return {"running": ops.running}


@app.post("/api/roads/{road_id}")
async def control_road(road_id: str, body: RoadControl):
    if road_id not in ops.world.net.roads:
        raise HTTPException(404, f"No road {road_id}")
    if body.closed:
        ops.world.close_road(road_id, body.reason, None)
    else:
        ops.world.open_road(road_id)
    await ops.broadcast_world()
    return next(r for r in ops.world.net.to_list() if r["id"] == road_id)


@app.post("/api/reset")
async def reset():
    await ops.reset()
    return {"ok": True}


@app.get("/api/meta")
async def meta():
    return {"districts": DISTRICTS, "hazards": HAZARDS, "levels": LEVELS, "sensors": SENSORS}


@app.websocket("/ws/live")
async def live(ws: WebSocket):
    await ws.accept()
    ops.hub.clients.add(ws)
    await ws.send_json({"type": "snapshot", **(await ops.snapshot())})
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        ops.hub.clients.discard(ws)


# Serve the built dashboard when it is bundled into the same container.
if settings.static_dir.is_dir():
    app.mount("/assets", StaticFiles(directory=settings.static_dir / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        f = settings.static_dir / path
        if path and f.is_file():
            return FileResponse(f)
        return FileResponse(settings.static_dir / "index.html")
