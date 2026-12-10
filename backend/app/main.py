import logging
import re
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import (
    FastAPI,
    HTTPException,
    Query,
    Request,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi import Path as ApiPath
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.config import settings
from app.data.karnataka import DISTRICTS, SENSORS
from app.data.supply_chain import ITEM_TYPES, PRIORITIES
from app.engine.risk import HAZARDS, LEVELS
from app.llm.providers import _safe_err
from app.operations import Operations

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger(__name__)

ops = Operations(settings)
ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{2,40}$")
MAX_BODY_BYTES = 64 * 1024


def _clean_text(v: str) -> str:
    return re.sub(r"[\x00-\x1f\x7f]", " ", v).strip()


def _parse_origins(raw: str) -> list[str]:
    origins = [o.strip() for o in raw.split(",") if o.strip() and o.strip() != "*"]
    return origins or ["http://localhost:5173"]


@asynccontextmanager
async def lifespan(_: FastAPI):
    await ops.start()
    yield
    await ops.stop()


app = FastAPI(title="Disaster Response Engine", version="2.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_parse_origins(settings.allowed_origins),
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)


@app.middleware("http")
async def request_size_and_security_headers(request: Request, call_next):
    cl = request.headers.get("content-length")
    if cl:
        try:
            if int(cl) > MAX_BODY_BYTES:
                return JSONResponse(
                    status_code=413,
                    content={"error": "payload_too_large", "message": "Request payload exceeds 64 KB limit."},
                )
        except ValueError:
            return JSONResponse(
                status_code=400,
                content={"error": "invalid_content_length", "message": "Invalid Content-Length header."},
            )
    if request.method in ("POST", "PUT", "PATCH"):
        body = await request.body()
        if len(body) > MAX_BODY_BYTES:
            return JSONResponse(
                status_code=413,
                content={"error": "payload_too_large", "message": "Request payload exceeds 64 KB limit."},
            )
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


@app.exception_handler(Exception)
async def global_exception_handler(_request: Request, exc: Exception):
    log.error("Unhandled error (%s): %s", type(exc).__name__, _safe_err(exc))
    return JSONResponse(
        status_code=500,
        content={"error": "internal_error", "message": "An unexpected internal error occurred."},
    )


class FieldReport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    district: str = Field(min_length=2, max_length=10, pattern=r"^[A-Z]{2,6}$", description="District code, e.g. BLR")
    hazard: Literal["flood", "landslide", "heavy_rain"]
    level: Literal["Yellow", "Orange", "Red"]
    note: str = Field(default="", max_length=400)
    reporter: str = Field(default="", max_length=80)

    @field_validator("note", "reporter")
    @classmethod
    def sanitize_text(cls, v: str) -> str:
        return _clean_text(v)


class SensorReading(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sensor_id: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    value: float = Field(ge=0, le=1000)


class SimulationControl(BaseModel):
    model_config = ConfigDict(extra="forbid")
    running: bool


class RoadControl(BaseModel):
    model_config = ConfigDict(extra="forbid")
    closed: bool
    reason: str = Field(default="Closed by control room", min_length=1, max_length=120)

    @field_validator("reason")
    @classmethod
    def sanitize_reason(cls, v: str) -> str:
        cleaned = _clean_text(v)
        return cleaned or "Closed by control room"


class ReliefRequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    district: str = Field(min_length=2, max_length=10, pattern=r"^[A-Z]{2,6}$")
    item_type: Literal["water_kits", "food_mres", "medical_supplies"]
    quantity: int = Field(ge=1, le=5000)
    priority: Literal["critical", "high", "normal"] = "high"
    note: str = Field(default="", max_length=300)
    requester: str = Field(default="", max_length=80)

    @field_validator("note", "requester")
    @classmethod
    def sanitize_text(cls, v: str) -> str:
        return _clean_text(v)


class HazardTriggerBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    district: str = Field(min_length=2, max_length=10, pattern=r"^[A-Z]{2,6}$")
    hazard: Literal["flood", "landslide", "heavy_rain"] = "flood"
    level: Literal["Yellow", "Orange", "Red"] = "Red"
    road_id: str | None = Field(default=None, min_length=2, max_length=20, pattern=r"^[A-Za-z0-9_-]+$")
    note: str = Field(default="", max_length=300)

    @field_validator("note")
    @classmethod
    def sanitize_note(cls, v: str) -> str:
        return _clean_text(v)


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "llm": ops.llm.status(),
        "services": {"google_maps": ops.maps.status()},
        "simulation": ops.running,
    }


@app.get("/api/snapshot")
async def snapshot():
    return await ops.snapshot()


@app.get("/api/incidents")
async def list_incidents(
    limit: int = Query(50, ge=1, le=200),
    district: str | None = Query(default=None, min_length=2, max_length=10, pattern=r"^[A-Z]{2,6}$"),
    level: Literal["Green", "Yellow", "Orange", "Red"] | None = None,
):
    if district is not None and district not in DISTRICTS:
        raise HTTPException(422, f"Unknown district {district}")
    return {"incidents": await ops.store.list(limit, district, level)}


@app.get("/api/incidents/{incident_id}")
async def get_incident(incident_id: str = ApiPath(min_length=2, max_length=40)):
    if not ID_PATTERN.match(incident_id):
        raise HTTPException(422, "Invalid incident id")
    inc = ops.active.get(incident_id) or await ops.store.get(incident_id)
    if inc is None:
        raise HTTPException(404, f"No incident {incident_id}")
    return inc


@app.post("/api/incidents", status_code=201)
async def report_incident(body: FieldReport):
    if body.district not in DISTRICTS:
        raise HTTPException(422, f"Unknown district {body.district}")
    return await ops.report(body.district, body.hazard, body.level, body.note, body.reporter)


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
async def control_road(
    body: RoadControl,
    road_id: str = ApiPath(min_length=2, max_length=20, pattern=r"^[A-Za-z0-9_-]+$"),
):
    if road_id not in ops.world.net.roads:
        raise HTTPException(404, f"No road {road_id}")
    res = await ops.set_road_status(road_id, body.closed, body.reason)
    return res["road"]


@app.get("/api/supply/state")
async def supply_state():
    return ops.world.supply.to_dict()


@app.post("/api/supply/requests", status_code=201)
async def create_relief_request(body: ReliefRequestBody):
    if body.district not in DISTRICTS:
        raise HTTPException(422, f"Unknown district {body.district}")
    return await ops.request_relief(
        district=body.district,
        item_type=body.item_type,
        quantity=body.quantity,
        priority=body.priority,
        note=body.note,
        requester=body.requester,
    )


@app.get("/api/supply/requests/{request_id}")
async def get_relief_request(request_id: str = ApiPath(min_length=2, max_length=40)):
    if not ID_PATTERN.match(request_id):
        raise HTTPException(422, "Invalid request id")
    req = ops.world.supply.requests.get(request_id)
    if req is None:
        raise HTTPException(404, f"No relief request {request_id}")
    return req


@app.post("/api/hazards/trigger", status_code=201)
async def trigger_hazard(body: HazardTriggerBody):
    if body.district not in DISTRICTS:
        raise HTTPException(422, f"Unknown district {body.district}")
    if body.road_id is not None and body.road_id not in ops.world.net.roads:
        raise HTTPException(422, f"Unknown road {body.road_id}")
    return await ops.trigger_hazard(
        district=body.district,
        hazard=body.hazard,
        level=body.level,
        road_id=body.road_id,
        note=body.note,
    )


@app.post("/api/supply/watchdog/check")
async def watchdog_check():
    events = await ops.watchdog_check()
    return {"checked": True, "events": events}


@app.post("/api/reset")
async def reset():
    await ops.reset()
    return {"ok": True}


@app.get("/api/meta")
async def meta():
    return {
        "districts": DISTRICTS,
        "hazards": HAZARDS,
        "levels": LEVELS,
        "sensors": SENSORS,
        "item_types": ITEM_TYPES,
        "priorities": PRIORITIES,
    }


@app.websocket("/ws/live")
async def live(ws: WebSocket):
    await ws.accept()
    ops.hub.clients.add(ws)
    try:
        await ws.send_json({"type": "snapshot", **(await ops.snapshot())})
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        ops.hub.clients.discard(ws)


# Serve the built dashboard when it is bundled into the same container.
if settings.static_dir.is_dir():
    static_root = settings.static_dir.resolve()
    app.mount("/assets", StaticFiles(directory=settings.static_dir / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        if path:
            candidate = (static_root / path).resolve()
            if candidate.is_relative_to(static_root) and candidate.is_file():
                return FileResponse(candidate)
        return FileResponse(static_root / "index.html")
