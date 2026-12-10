import heapq
from dataclasses import dataclass, field

from app.data.karnataka import ROADS

AVG_SPEED_KMPH = 55
GHAT_SPEED_KMPH = 35


def edge_id(a: str, b: str) -> str:
    return "-".join(sorted((a, b)))


@dataclass
class Road:
    id: str
    a: str
    b: str
    km: float
    ghat: bool
    blocked: bool = False
    reason: str | None = None
    blocked_by: str | None = None

    @property
    def minutes(self) -> float:
        speed = GHAT_SPEED_KMPH if self.ghat else AVG_SPEED_KMPH
        return round(self.km / speed * 60, 1)


@dataclass
class Route:
    path: list[str]
    km: float
    minutes: float
    roads: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"path": self.path, "km": self.km, "minutes": self.minutes, "roads": self.roads}


class RoadNetwork:
    """Undirected road graph with closures. Shortest paths by travel time."""

    def __init__(self, roads=ROADS):
        self.roads: dict[str, Road] = {}
        self.adj: dict[str, list[str]] = {}
        for a, b, km, ghat in roads:
            rid = edge_id(a, b)
            self.roads[rid] = Road(rid, a, b, km, ghat)
            self.adj.setdefault(a, []).append(b)
            self.adj.setdefault(b, []).append(a)

    def set_blocked(self, rid: str, blocked: bool, reason: str | None = None, by: str | None = None) -> Road:
        road = self.roads[rid]
        road.blocked = blocked
        road.reason = reason if blocked else None
        road.blocked_by = by if blocked else None
        return road

    def roads_touching(self, district: str) -> list[Road]:
        return [self.roads[edge_id(district, n)] for n in self.adj.get(district, [])]

    def shortest_path(self, start: str, end: str) -> Route | None:
        if start not in self.adj or end not in self.adj:
            return None
        if start == end:
            return Route([start], 0.0, 0.0)

        best = {start: 0.0}
        prev: dict[str, str] = {}
        heap = [(0.0, start)]
        while heap:
            cost, node = heapq.heappop(heap)
            if node == end:
                break
            if cost > best.get(node, float("inf")):
                continue
            for nxt in self.adj[node]:
                road = self.roads[edge_id(node, nxt)]
                if road.blocked:
                    continue
                c = cost + road.minutes
                if c < best.get(nxt, float("inf")):
                    best[nxt] = c
                    prev[nxt] = node
                    heapq.heappush(heap, (c, nxt))

        if end not in best:
            return None
        path = [end]
        while path[-1] != start:
            path.append(prev[path[-1]])
        path.reverse()
        road_ids = [edge_id(path[i], path[i + 1]) for i in range(len(path) - 1)]
        km = sum(self.roads[r].km for r in road_ids)
        return Route(path, round(km, 1), round(best[end], 1), road_ids)

    def to_list(self) -> list[dict]:
        return [
            {"id": r.id, "a": r.a, "b": r.b, "km": r.km, "minutes": r.minutes, "ghat": r.ghat,
             "blocked": r.blocked, "reason": r.reason, "blocked_by": r.blocked_by}
            for r in self.roads.values()
        ]
