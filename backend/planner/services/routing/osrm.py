"""OSRM (car profile): no distance limit, used for long hauls and as a fallback.

OSRM has no truck profile, so the planner applies a truck speed cap to its times.
"""

from __future__ import annotations

from django.conf import settings

from ..geometry import LatLon, decode_polyline
from ..http import UpstreamError, request_json
from .base import RouteGeometry, Vehicle, accumulate_roads, build_from_segments


class OsrmProvider:
    name = "osrm-car"

    def __init__(self, base_url: str | None = None):
        self.base_url = (base_url or settings.PLANNER["OSRM_URL"]).rstrip("/")

    def supports(self, origin: LatLon, destination: LatLon) -> bool:
        return True

    def route(
        self, waypoints: list[LatLon], vehicle: Vehicle, alternatives: int
    ) -> list[RouteGeometry]:
        coord_str = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in waypoints)
        params = {
            "overview": "full",
            "geometries": "polyline6",
            "annotations": "duration",
            "steps": "true",
            "continue_straight": "true",  # no U-turns at via points
        }
        if alternatives and len(waypoints) == 2:
            params["alternatives"] = str(alternatives)
        payload = request_json(
            self.name, "GET", f"{self.base_url}/route/v1/driving/{coord_str}", params=params
        )
        if payload.get("code") != "Ok":
            raise UpstreamError(self.name, payload.get("message") or payload.get("code", "error"))
        return [self._parse(route) for route in payload["routes"]]

    def _parse(self, route: dict) -> RouteGeometry:
        coords = decode_polyline(route["geometry"], 6)
        seg_times: list[float] = []
        roads: list[tuple[list[str], float]] = []
        for leg in route["legs"]:
            seg_times.extend(leg["annotation"]["duration"])
            for step in leg.get("steps", []):
                name = step.get("ref") or step.get("name") or ""
                # "ref" may hold several refs ("I 80; US 6"): keep the first.
                roads.append(([name.split(";")[0]], step.get("distance", 0.0)))
        # Overview geometry and per-leg annotations line up segment-for-segment.
        if len(seg_times) != len(coords) - 1:
            seg_times = _rescale(seg_times, len(coords) - 1, route["duration"])
        return build_from_segments(coords, seg_times, self.name, accumulate_roads(roads))


def _rescale(seg_times: list[float], n: int, total: float) -> list[float]:
    """Defensive fallback if annotation and geometry lengths ever disagree."""
    return [total / n] * n if n else []
