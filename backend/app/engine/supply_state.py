"""Supply chain operational state: regional warehouses, supply fleet, and active dispatches."""
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.data.supply_chain import ITEM_TYPES, SUPPLY_FLEET, WAREHOUSES
from app.engine.routing import RoadNetwork, Route


@dataclass
class Warehouse:
    id: str
    name: str
    district: str
    lat: float
    lon: float
    stock: dict[str, int]
    reserved: dict[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for item in ITEM_TYPES:
            self.stock.setdefault(item, 0)
            self.reserved.setdefault(item, 0)

    def available(self, item_type: str) -> int:
        return max(0, self.stock.get(item_type, 0) - self.reserved.get(item_type, 0))

    def reserve(self, item_type: str, qty: int) -> int:
        if qty <= 0 or item_type not in ITEM_TYPES:
            return 0
        avail = self.available(item_type)
        taken = min(qty, avail)
        if taken > 0:
            self.reserved[item_type] = self.reserved.get(item_type, 0) + taken
        return taken

    def release(self, item_type: str, qty: int) -> int:
        if qty <= 0 or item_type not in ITEM_TYPES:
            return 0
        cur = self.reserved.get(item_type, 0)
        released = min(qty, cur)
        self.reserved[item_type] = cur - released
        return released

    def reserve_bundle(self, items: dict[str, int]) -> bool:
        """Atomically reserve multiple item types; roll back all if any item is short."""
        taken: list[tuple[str, int]] = []
        for item_type, qty in items.items():
            if qty <= 0 or item_type not in ITEM_TYPES or self.available(item_type) < qty:
                for prev_item, prev_qty in taken:
                    self.release(prev_item, prev_qty)
                return False
            self.reserve(item_type, qty)
            taken.append((item_type, qty))
        return True

    def fulfill(self, item_type: str, qty: int) -> None:
        if qty <= 0 or item_type not in ITEM_TYPES:
            return
        cur_res = self.reserved.get(item_type, 0)
        cur_stock = self.stock.get(item_type, 0)
        deduct = min(qty, cur_stock)
        self.stock[item_type] = cur_stock - deduct
        self.reserved[item_type] = max(0, cur_res - deduct)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "district": self.district,
            "lat": self.lat,
            "lon": self.lon,
            "inventory": {
                item: {
                    "label": ITEM_TYPES[item],
                    "total": self.stock[item],
                    "reserved": self.reserved[item],
                    "available": self.available(item),
                }
                for item in ITEM_TYPES
            },
        }


@dataclass
class SupplyVehicle:
    id: str
    base: str
    kind: str
    capacity: int
    status: str = "available"  # available | en_route | rerouted | blocked
    dispatch_id: str | None = None
    target: str | None = None
    busy_until: float = 0.0

    def to_dict(self, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        return {
            "id": self.id,
            "base": self.base,
            "kind": self.kind,
            "capacity": self.capacity,
            "status": self.status,
            "dispatch_id": self.dispatch_id,
            "target": self.target,
            "free_in_s": max(0, round(self.busy_until - now)) if self.status != "available" else 0,
        }


@dataclass
class SupplyDispatch:
    id: str
    request_id: str
    warehouse_id: str
    warehouse_district: str
    target_district: str
    vehicle_id: str
    item_type: str
    quantity: int
    route_path: list[str]
    route_roads: list[str]
    km: float
    eta_min: float
    routing_source: str
    status: str = "en_route"  # en_route | rerouted | blocked_no_route | delivered
    reroute_count: int = 0
    reroute_history: list[dict] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds"))
    eta_at: float = 0.0

    def to_dict(self, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        return {
            "id": self.id,
            "request_id": self.request_id,
            "warehouse_id": self.warehouse_id,
            "warehouse_district": self.warehouse_district,
            "target_district": self.target_district,
            "vehicle_id": self.vehicle_id,
            "item_type": self.item_type,
            "quantity": self.quantity,
            "route_path": list(self.route_path),
            "route_roads": list(self.route_roads),
            "km": self.km,
            "eta_min": self.eta_min,
            "routing_source": self.routing_source,
            "status": self.status,
            "reroute_count": self.reroute_count,
            "reroute_history": list(self.reroute_history),
            "created_at": self.created_at,
            "eta_in_s": max(0, round(self.eta_at - now)) if self.status in ("en_route", "rerouted") else 0,
        }


class SupplyState:
    """Tracks Karnataka warehouses, supply fleet vehicles, dispatches, and requests."""

    def __init__(self, scale: float = 1.0):
        self.scale = scale
        self.warehouses: dict[str, Warehouse] = {}
        self.fleet: dict[str, SupplyVehicle] = {}
        self.dispatches: dict[str, SupplyDispatch] = {}
        self.requests: dict[str, dict] = {}
        self.agent_thoughts: list[dict] = []
        self.seq_req = 0
        self.seq_disp = 0
        self.reset()

    def reset(self) -> None:
        self.warehouses = {
            wid: Warehouse(wid, name, district, lat, lon, dict(stock))
            for wid, name, district, lat, lon, stock in WAREHOUSES
        }
        self.fleet = {
            vid: SupplyVehicle(vid, base, kind, cap)
            for vid, base, kind, cap in SUPPLY_FLEET
        }
        self.dispatches = {}
        self.requests = {}
        self.agent_thoughts = []
        self.seq_req = 0
        self.seq_disp = 0

    def next_request_id(self) -> str:
        self.seq_req += 1
        now = datetime.now(UTC)
        return f"REQ-{now:%m%d}-{self.seq_req:04d}"

    def next_dispatch_id(self) -> str:
        self.seq_disp += 1
        now = datetime.now(UTC)
        return f"DSP-{now:%m%d}-{self.seq_disp:04d}"

    def add_thought(self, thought: dict) -> None:
        self.agent_thoughts.insert(0, thought)
        if len(self.agent_thoughts) > 120:
            self.agent_thoughts = self.agent_thoughts[:120]

    def warehouse_candidates(self, net: RoadNetwork, target_district: str, item_type: str) -> list[dict]:
        """Rank regional warehouses that have available stock and a safe path to target."""
        out: list[dict] = []
        for w in self.warehouses.values():
            avail = w.available(item_type)
            if avail <= 0:
                continue
            route = net.shortest_path(w.district, target_district)
            if route is None:
                continue
            out.append({
                "warehouse_id": w.id,
                "name": w.name,
                "district": w.district,
                "available": avail,
                "route": route,
                "eta_min": route.minutes,
                "km": route.km,
            })
        out.sort(key=lambda c: (c["eta_min"], -c["available"]))
        return out

    def vehicle_candidates(self, net: RoadNetwork, origin_district: str, item_type: str) -> list[dict]:
        """Rank available supply vehicles by travel time to the origin warehouse."""
        out: list[dict] = []
        prefer_med = item_type == "medical_supplies"
        for v in self.fleet.values():
            if v.status != "available":
                continue
            route = net.shortest_path(v.base, origin_district)
            if route is None:
                continue
            kind_rank = 0 if (prefer_med and v.kind == "med_van") else 1
            out.append({
                "vehicle_id": v.id,
                "base": v.base,
                "kind": v.kind,
                "capacity": v.capacity,
                "route_to_hub": route,
                "hub_eta_min": route.minutes,
                "kind_rank": kind_rank,
            })
        out.sort(key=lambda c: (c["hub_eta_min"], c["kind_rank"], -c["capacity"]))
        return out

    def commit_dispatch(
        self,
        request_id: str,
        warehouse_id: str,
        target_district: str,
        vehicle_id: str,
        item_type: str,
        quantity: int,
        route: Route,
        routing_source: str,
    ) -> SupplyDispatch | None:
        w = self.warehouses.get(warehouse_id)
        v = self.fleet.get(vehicle_id)
        if w is None or v is None or v.status != "available":
            return None
        reserved = w.reserve(item_type, quantity)
        if reserved <= 0:
            return None
        now = time.time()
        eta_min = max(route.minutes, 1.0 if warehouse_id and w.district != target_district else 0.0)
        travel_s = max(eta_min, 2.0) * self.scale
        disp_id = self.next_dispatch_id()
        disp = SupplyDispatch(
            id=disp_id,
            request_id=request_id,
            warehouse_id=w.id,
            warehouse_district=w.district,
            target_district=target_district,
            vehicle_id=v.id,
            item_type=item_type,
            quantity=reserved,
            route_path=list(route.path),
            route_roads=list(route.roads),
            km=route.km,
            eta_min=eta_min,
            routing_source=routing_source,
            status="en_route",
            eta_at=now + travel_s,
        )
        v.status = "en_route"
        v.dispatch_id = disp_id
        v.target = target_district
        v.busy_until = now + travel_s + (10.0 * self.scale)
        self.dispatches[disp_id] = disp
        return disp

    def tick(self, net: RoadNetwork) -> bool:
        """Complete delivered dispatches and free returning supply fleet vehicles."""
        now = time.time()
        changed = False
        for d in self.dispatches.values():
            if d.status in ("en_route", "rerouted") and now >= d.eta_at:
                d.status = "delivered"
                w = self.warehouses.get(d.warehouse_id)
                if w:
                    w.fulfill(d.item_type, d.quantity)
                req = self.requests.get(d.request_id)
                if req:
                    all_disps = [self.dispatches[did] for did in req.get("dispatch_ids", []) if did in self.dispatches]
                    if all_disps and all(x.status == "delivered" for x in all_disps):
                        req["status"] = "delivered" if req.get("unfulfilled_qty", 0) == 0 else "partial"
                changed = True
        for v in self.fleet.values():
            if v.status != "available" and now >= v.busy_until:
                v.status, v.dispatch_id, v.target = "available", None, None
                changed = True
        return changed

    def active_dispatches(self) -> list[SupplyDispatch]:
        return [d for d in self.dispatches.values() if d.status in ("en_route", "rerouted", "blocked_no_route")]

    def summary(self) -> dict:
        total_avail = sum(w.available(i) for w in self.warehouses.values() for i in ITEM_TYPES)
        total_reserved = sum(w.reserved.get(i, 0) for w in self.warehouses.values() for i in ITEM_TYPES)
        fleet_avail = sum(1 for v in self.fleet.values() if v.status == "available")
        active = sum(1 for d in self.dispatches.values() if d.status in ("en_route", "rerouted"))
        rerouted = sum(1 for d in self.dispatches.values() if d.reroute_count > 0)
        return {
            "warehouses_count": len(self.warehouses),
            "stock_available": total_avail,
            "stock_reserved": total_reserved,
            "fleet_available": fleet_avail,
            "fleet_total": len(self.fleet),
            "dispatches_active": active,
            "dispatches_rerouted": rerouted,
            "requests_total": len(self.requests),
        }

    def to_dict(self) -> dict:
        now = time.time()
        reqs = sorted(self.requests.values(), key=lambda r: r["created_at"], reverse=True)[:40]
        disps = sorted(self.dispatches.values(), key=lambda d: d.created_at, reverse=True)[:50]
        return {
            "warehouses": [w.to_dict() for w in self.warehouses.values()],
            "fleet": [v.to_dict(now) for v in self.fleet.values()],
            "dispatches": [d.to_dict(now) for d in disps],
            "requests": reqs,
            "agent_thoughts": self.agent_thoughts[:60],
            "item_types": ITEM_TYPES,
            "summary": self.summary(),
        }
