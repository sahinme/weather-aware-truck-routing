"""Produce exactly N distinct, sensible route options.

Public routing APIs usually return 1–2 alternatives rather than the 3 the product needs,
so when the provider's native alternatives fall short we generate candidates by routing
through "via" points offset perpendicular to the origin→destination line, then keep only
candidates that are

* distinct: share less than ``MAX_OVERLAP`` of their length with every kept route,
* reasonable: at most ``MAX_DETOUR_RATIO`` × the fastest drive time,
* clean: no doubling back on themselves (a via point that dragged the route into a spur).
"""

from __future__ import annotations

import logging
import math
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from django.core.cache import cache

from ..geometry import (
    LatLon,
    haversine_m,
    initial_bearing,
    offset_point,
    point_at,
    resample,
)
from ..http import UpstreamError
from .base import RouteGeometry, RoutingProvider, Vehicle

logger = logging.getLogger(__name__)

MAX_OVERLAP = 0.80
MAX_DETOUR_RATIO = 1.6
OVERLAP_SAMPLE_M = 4_000
OVERLAP_RADIUS_M = 1_500
VIA_OFFSETS = (0.15, -0.15, 0.30, -0.30)  # fraction of crow-fly distance, +right/-left
CACHE_TTL_S = 15 * 60


@dataclass
class RouteOptions:
    routes: list[RouteGeometry]
    provider: str
    notes: list[str] = field(default_factory=list)


class RouteOptionsService:
    def __init__(self, providers: list[RoutingProvider], count: int = 3):
        self.providers = providers
        self.count = count

    def get_options(self, origin: LatLon, destination: LatLon, vehicle: Vehicle) -> RouteOptions:
        key = _cache_key(origin, destination, vehicle, self.count)
        if (hit := cache.get(key)) is not None:
            return hit

        errors: list[str] = []
        best: RouteOptions | None = None
        for provider in self.providers:
            if not provider.supports(origin, destination):
                continue
            try:
                options = self._from_provider(provider, origin, destination, vehicle)
            except UpstreamError as exc:
                logger.warning("Provider %s failed: %s", provider.name, exc)
                errors.append(str(exc))
                continue
            if best is None or len(options.routes) > len(best.routes):
                best = options
            if len(best.routes) >= self.count:
                break
        if best is None or not best.routes:
            reason = "; ".join(errors) or "no route found between these points"
            raise UpstreamError("routing", reason)
        if errors:
            best.notes.append(f"Primary router unavailable; routes from {best.provider}.")
        cache.set(key, best, CACHE_TTL_S)
        return best

    def _from_provider(
        self, provider: RoutingProvider, origin: LatLon, destination: LatLon, vehicle: Vehicle
    ) -> RouteOptions:
        kept: list[RouteGeometry] = []
        native = provider.route([origin, destination], vehicle, alternatives=self.count - 1)
        if not native:
            return RouteOptions([], provider.name)
        max_drive_s = min(r.drive_s for r in native) * MAX_DETOUR_RATIO
        for route in native:
            _consider(route, kept, max_drive_s)

        if len(kept) < self.count:
            for route in self._via_candidates(provider, origin, destination, vehicle):
                _consider(route, kept, max_drive_s)
                if len(kept) >= self.count:
                    break

        kept.sort(key=lambda r: r.drive_s)
        notes = []
        if len(kept) < self.count:
            notes.append(
                f"Only {len(kept)} distinct, reasonable route(s) exist between these points."
            )
        return RouteOptions(kept[: self.count], provider.name, notes)

    def _via_candidates(
        self, provider: RoutingProvider, origin: LatLon, destination: LatLon, vehicle: Vehicle
    ) -> list[RouteGeometry]:
        crow = haversine_m(origin, destination)
        mid = point_at([origin, destination], [0.0, crow], crow / 2)
        bearing = initial_bearing(origin, destination)
        vias = [
            offset_point(mid, bearing + (90 if f > 0 else -90), abs(f) * crow) for f in VIA_OFFSETS
        ]

        def fetch(via: LatLon) -> list[RouteGeometry]:
            try:
                return provider.route([origin, via, destination], vehicle, alternatives=0)
            except UpstreamError as exc:
                logger.info("Via candidate %s rejected: %s", via, exc)
                return []

        with ThreadPoolExecutor(max_workers=len(vias)) as pool:
            results = list(pool.map(fetch, vias))
        return [route for batch in results for route in batch]


def _consider(candidate: RouteGeometry, kept: list[RouteGeometry], max_drive_s: float) -> None:
    if candidate.drive_s > max_drive_s or _doubles_back(candidate):
        return
    if all(
        overlap(candidate, other) < MAX_OVERLAP and overlap(other, candidate) < MAX_OVERLAP
        for other in kept
    ):
        kept.append(candidate)


def overlap(a: RouteGeometry, b: RouteGeometry) -> float:
    """Fraction of route `a`'s length lying within OVERLAP_RADIUS_M of route `b`."""
    a_pts = resample(a.coords, a.cum_dist_m, OVERLAP_SAMPLE_M)
    b_cells = _cell_index(resample(b.coords, b.cum_dist_m, OVERLAP_RADIUS_M / 2))
    near = sum(1 for p in a_pts if _near_any(p, b_cells))
    return near / len(a_pts)


def _doubles_back(route: RouteGeometry) -> bool:
    """True if the route revisits a stretch it already drove (a via-point spur)."""
    pts = resample(route.coords, route.cum_dist_m, 1_000)
    seen: dict[tuple[int, int], int] = {}
    revisits = 0
    for i, p in enumerate(pts):
        cell = _cell(p, 500)
        if cell in seen and i - seen[cell] > 5:
            revisits += 1
        seen.setdefault(cell, i)
    return revisits > max(3, 0.02 * len(pts))


_CELL_M = OVERLAP_RADIUS_M


def _cell(p: LatLon, size_m: float = _CELL_M) -> tuple[int, int]:
    deg_lat = size_m / 111_320
    deg_lon = deg_lat / max(0.2, math.cos(math.radians(p[0])))
    return (math.floor(p[0] / deg_lat), math.floor(p[1] / deg_lon))


def _cell_index(points: list[LatLon]) -> dict[tuple[int, int], list[LatLon]]:
    index: dict[tuple[int, int], list[LatLon]] = {}
    for p in points:
        index.setdefault(_cell(p), []).append(p)
    return index


def _near_any(p: LatLon, cells: dict[tuple[int, int], list[LatLon]]) -> bool:
    ci, cj = _cell(p)
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            for q in cells.get((ci + di, cj + dj), ()):
                if haversine_m(p, q) <= OVERLAP_RADIUS_M:
                    return True
    return False


def _cache_key(origin: LatLon, destination: LatLon, vehicle: Vehicle, count: int) -> str:
    return (
        f"routes:v1:{origin[0]:.4f},{origin[1]:.4f}:{destination[0]:.4f},{destination[1]:.4f}"
        f":{round(vehicle.gross_weight_lb, -3):.0f}:{count}"
    )
