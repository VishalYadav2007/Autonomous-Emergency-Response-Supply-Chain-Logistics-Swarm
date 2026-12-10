"""Mutable operational picture: road closures, unit availability, shelter load.

Time is compressed for the simulation: one simulated minute of travel or work
passes in `seconds_per_sim_minute` real seconds.
"""
import asyncio
import time
from dataclasses import dataclass, asdict

from app.data.karnataka import AMBULANCES, DISTRICTS, RESCUE_UNITS, SHELTERS
from app.engine.routing import RoadNetwork, Route
from app.engine.supply_state import SupplyState

ON_SCENE_MINUTES = 45
ROAD_CLOSURE_MINUTES = 240


@dataclass
class Unit:
    id: str
    kind: str          # ambulance | boat | fire_rescue
    base: str          # home district
    grade: str = ""    # ALS / BLS for ambulances
    status: str = "available"   # available | dispatched
    incident_id: str | None = None
    target: str | None = None
    busy_until: float = 0.0


@dataclass
class Shelter:
    id: str
    name: str
    district: str
    capacity: int
    occupied: int

    @property
    def free(self) -> int:
        return self.capacity - self.occupied


@dataclass
class Candidate:
    id: str
    district: str
    route: Route
    detail: dict

    def to_dict(self) -> dict:
        return {"id": self.id, "district": self.district, "eta_min": self.route.minutes,
                "km": self.route.km, "path": self.route.path, **self.detail}


class World:
    def __init__(self, seconds_per_sim_minute: float = 1.0):
        self.scale = seconds_per_sim_minute
        self.lock = asyncio.Lock()
        self.reset()

    def reset(self) -> None:
        self.net = RoadNetwork()
        self.units: dict[str, Unit] = {}
        for uid, d, grade in AMBULANCES:
            self.units[uid] = Unit(uid, "ambulance", d, grade)
        for uid, d, kind in RESCUE_UNITS:
            self.units[uid] = Unit(uid, kind, d)
        self.shelters = {sid: Shelter(sid, name, d, cap, occ) for sid, name, d, cap, occ in SHELTERS}
        self.road_reopen_at: dict[str, float] = {}
        self.supply = SupplyState(self.scale)

    # ---- queries -------------------------------------------------------
    def unit_candidates(self, kind: str, district: str, limit: int = 5) -> list[Candidate]:
        out = []
        for u in self.units.values():
            if u.kind != kind or u.status != "available":
                continue
            route = self.net.shortest_path(u.base, district)
            if route is None:
                continue
            out.append(Candidate(u.id, u.base, route, {"grade": u.grade} if u.grade else {}))
        out.sort(key=lambda c: c.route.minutes)
        return out[:limit]

    def shelter_candidates(self, district: str, needed: int, limit: int = 5) -> list[Candidate]:
        out = []
        for s in self.shelters.values():
            if s.free <= 0:
                continue
            route = self.net.shortest_path(district, s.district)
            if route is None:
                continue
            out.append(Candidate(s.id, s.district, route,
                                 {"name": s.name, "free": s.free, "capacity": s.capacity,
                                  "fits_all": s.free >= needed}))
        # Prefer shelters that can take everyone, then by travel time.
        out.sort(key=lambda c: (not c.detail["fits_all"], c.route.minutes))
        return out[:limit]

    # ---- mutations -----------------------------------------------------
    def dispatch(self, unit_id: str, incident_id: str, target: str, eta_min: float) -> bool:
        u = self.units.get(unit_id)
        if u is None or u.status != "available":
            return False
        u.status = "dispatched"
        u.incident_id = incident_id
        u.target = target
        u.busy_until = time.time() + (eta_min * 2 + ON_SCENE_MINUTES) * self.scale
        return True

    def admit(self, shelter_id: str, people: int) -> int:
        s = self.shelters[shelter_id]
        taken = min(people, s.free)
        s.occupied += taken
        return taken

    def close_road(self, road_id: str, reason: str, by: str | None) -> None:
        self.net.set_blocked(road_id, True, reason, by)
        self.road_reopen_at[road_id] = time.time() + ROAD_CLOSURE_MINUTES * self.scale

    def open_road(self, road_id: str) -> None:
        self.net.set_blocked(road_id, False)
        self.road_reopen_at.pop(road_id, None)

    def tick(self) -> bool:
        """Return units whose task is done, reopen expired closures, drain shelters a little."""
        now = time.time()
        changed = False
        for u in self.units.values():
            if u.status == "dispatched" and now >= u.busy_until:
                u.status, u.incident_id, u.target = "available", None, None
                changed = True
        for rid, at in list(self.road_reopen_at.items()):
            if now >= at:
                self.open_road(rid)
                changed = True
        for s in self.shelters.values():
            # People return home as water recedes.
            if s.occupied > 0 and int(now) % 20 == 0:
                s.occupied = max(0, s.occupied - max(1, s.occupied // 50))
                changed = True
        if self.supply.tick(self.net):
            changed = True
        return changed

    # ---- views ---------------------------------------------------------
    def summary(self) -> dict:
        amb = [u for u in self.units.values() if u.kind == "ambulance"]
        cap = sum(s.capacity for s in self.shelters.values())
        occ = sum(s.occupied for s in self.shelters.values())
        return {
            "ambulances_available": sum(u.status == "available" for u in amb),
            "ambulances_total": len(amb),
            "rescue_available": sum(u.status == "available" for u in self.units.values() if u.kind != "ambulance"),
            "rescue_total": sum(u.kind != "ambulance" for u in self.units.values()),
            "shelter_capacity": cap,
            "shelter_occupied": occ,
            "roads_closed": sum(r.blocked for r in self.net.roads.values()),
            **self.supply.summary(),
        }

    def to_dict(self) -> dict:
        now = time.time()
        units = []
        for u in self.units.values():
            d = asdict(u)
            d["free_in_s"] = max(0, round(u.busy_until - now)) if u.status == "dispatched" else 0
            del d["busy_until"]
            units.append(d)
        return {
            "districts": [{"code": k, **v} for k, v in DISTRICTS.items()],
            "roads": self.net.to_list(),
            "units": units,
            "shelters": [{**asdict(s), "free": s.free} for s in self.shelters.values()],
            "supply": self.supply.to_dict(),
            "summary": self.summary(),
        }
