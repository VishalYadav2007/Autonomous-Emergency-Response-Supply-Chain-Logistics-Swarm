"""Google Maps Routes & Places integration with caching and Dijkstra fallback."""
import logging
import time
from dataclasses import dataclass

import httpx

from app.data.karnataka import DISTRICTS
from app.engine.routing import RoadNetwork, Route

log = logging.getLogger(__name__)

ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
PLACES_URL = "https://places.googleapis.com/v1/places:searchText"


@dataclass
class ComputedRoute:
    route: Route
    source: str  # "google_routes" | "dijkstra" | "local"


class GoogleMapsService:
    """Computes hazard-aware routes using Google Routes API when configured,
    always respecting blocked roads from RoadNetwork and falling back cleanly."""

    def __init__(self, api_key: str = "", timeout_s: float = 6.0, cache_ttl_s: float = 300.0, max_cache: int = 256):
        self.api_key = api_key.strip()
        self.timeout_s = timeout_s
        self.cache_ttl_s = cache_ttl_s
        self.max_cache = max(16, max_cache)
        if not (ROUTES_URL.startswith("https://") and PLACES_URL.startswith("https://")):
            raise ValueError("Google Maps endpoints must use HTTPS")
        self.client = httpx.AsyncClient(timeout=httpx.Timeout(timeout_s))
        self._route_cache: dict[tuple, tuple[float, float, float]] = {}
        self._places_cache: dict[str, tuple[float, list[dict]]] = {}

    def _put_cache(self, cache: dict, key, value) -> None:
        if len(cache) >= self.max_cache and key not in cache:
            oldest = next(iter(cache))
            cache.pop(oldest, None)
        cache[key] = value

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def status(self) -> dict:
        return {
            "configured": self.configured,
            "mode": "google_maps" if self.configured else "local_fallback",
            "routes_cached": len(self._route_cache),
        }

    def _http(self) -> httpx.AsyncClient:
        if self.client.is_closed:
            self.client = httpx.AsyncClient(timeout=httpx.Timeout(self.timeout_s))
        return self.client

    async def _fetch_google_route(self, base: Route, origin: str, dest: str) -> tuple[float, float] | None:
        o_info, d_info = DISTRICTS.get(origin), DISTRICTS.get(dest)
        if not o_info or not d_info:
            return None
        intermediates = [
            {"location": {"latLng": {"latitude": DISTRICTS[c]["lat"], "longitude": DISTRICTS[c]["lon"]}}}
            for c in base.path[1:-1]
            if c in DISTRICTS
        ]
        body: dict = {
            "origin": {"location": {"latLng": {"latitude": o_info["lat"], "longitude": o_info["lon"]}}},
            "destination": {"location": {"latLng": {"latitude": d_info["lat"], "longitude": d_info["lon"]}}},
            "travelMode": "DRIVE",
            "routingPreference": "TRAFFIC_AWARE",
        }
        if intermediates:
            body["intermediates"] = intermediates
        try:
            resp = await self._http().post(
                ROUTES_URL,
                json=body,
                headers={"X-Goog-Api-Key": self.api_key, "X-Goog-FieldMask": "routes.duration,routes.distanceMeters"},
            )
            if resp.status_code != 200:
                log.warning("Google Routes HTTP %s; falling back to Dijkstra", resp.status_code)
                return None
            routes = resp.json().get("routes") or []
            if not routes:
                return None
            dist_m = float(routes[0].get("distanceMeters", base.km * 1000))
            dur_str = str(routes[0].get("duration", "0s")).rstrip("s")
            return round(dist_m / 1000.0, 1), round(max(float(dur_str) / 60.0, 1.0), 1)
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            log.warning("Google Routes error (%s); falling back to Dijkstra", type(exc).__name__)
            return None

    async def compute_route(self, net: RoadNetwork, origin: str, dest: str) -> ComputedRoute | None:
        base = net.shortest_path(origin, dest)
        if base is None:
            return None
        if origin == dest:
            return ComputedRoute(base, "local")
        if not self.configured:
            return ComputedRoute(base, "dijkstra")

        cache_key = (origin, dest, tuple(base.path))
        now = time.monotonic()
        cached = self._route_cache.get(cache_key)
        if cached and (now - cached[0]) < self.cache_ttl_s:
            return ComputedRoute(Route(base.path, cached[1], cached[2], base.roads), "google_routes")

        fetched = await self._fetch_google_route(base, origin, dest)
        if fetched is None:
            return ComputedRoute(base, "dijkstra")
        km, minutes = fetched
        self._put_cache(self._route_cache, cache_key, (now, km, minutes))
        return ComputedRoute(Route(base.path, km, minutes, base.roads), "google_routes")

    async def search_places(self, query: str, max_results: int = 3) -> list[dict]:
        """Optional Places API lookup for Karnataka emergency hubs with caching."""
        clean = query.strip()[:120]
        if not self.configured or not clean:
            return []
        now = time.monotonic()
        cached = self._places_cache.get(clean)
        if cached and (now - cached[0]) < self.cache_ttl_s:
            return cached[1]
        try:
            resp = await self._http().post(
                PLACES_URL,
                json={"textQuery": f"{clean} Karnataka India", "maxResultCount": max(1, min(max_results, 5))},
                headers={
                    "X-Goog-Api-Key": self.api_key,
                    "X-Goog-FieldMask": "places.displayName,places.formattedAddress,places.location",
                },
            )
            if resp.status_code != 200:
                return []
            places = [
                {
                    "name": (p.get("displayName") or {}).get("text", ""),
                    "address": p.get("formattedAddress", ""),
                    "lat": (p.get("location") or {}).get("latitude"),
                    "lon": (p.get("location") or {}).get("longitude"),
                }
                for p in (resp.json().get("places") or [])
            ]
            self._put_cache(self._places_cache, clean, (now, places))
            return places
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return []

    async def close(self) -> None:
        if not self.client.is_closed:
            await self.client.aclose()
