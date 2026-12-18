"""Valhalla (truck costing): truck-legal roads, truck speeds, gross-weight restrictions."""

from __future__ import annotations

from django.conf import settings

from ..geometry import LatLon, decode_polyline, haversine_m
from ..http import request_json
from .base import RouteGeometry, Vehicle, accumulate_roads, build_from_segments


class ValhallaProvider:
    name = "valhalla-truck"

    # The public FOSSGIS instance rejects requests whose straight-line waypoint
    # distance exceeds 1,500 km. Keep head-room for detour via-points.
    MAX_CROW_KM = 1_250

    def __init__(self, base_url: str | None = None):
        self.base_url = (base_url or settings.PLANNER["VALHALLA_URL"]).rstrip("/")

    def supports(self, origin: LatLon, destination: LatLon) -> bool:
        return haversine_m(origin, destination) / 1000 <= self.MAX_CROW_KM

    def route(
        self, waypoints: list[LatLon], vehicle: Vehicle, alternatives: int
    ) -> list[RouteGeometry]:
        locations = []
        for i, (lat, lon) in enumerate(waypoints):
            loc: dict = {"lat": lat, "lon": lon}
            if 0 < i < len(waypoints) - 1:
                # Pass-through point (no stop, no U-turn) snapped to a major road so a
                # detour never turns into a spur down a residential street.
                loc.update(type="through", search_filter={"min_road_class": "primary"})
            locations.append(loc)

        body = {
            "locations": locations,
            "costing": "truck",
            "costing_options": {"truck": {"weight": round(vehicle.gross_weight_tonnes, 1)}},
            "units": "kilometers",
            "directions_options": {"units": "kilometers"},
        }
        if alternatives and len(waypoints) == 2:
            body["alternates"] = alternatives

        payload = request_json(self.name, "POST", f"{self.base_url}/route", json=body)
        trips = [payload["trip"], *(alt["trip"] for alt in payload.get("alternates", []))]
        return [self._parse_trip(trip) for trip in trips]

    def _parse_trip(self, trip: dict) -> RouteGeometry:
        coords: list[LatLon] = []
        seg_times: list[float] = []
        roads: list[tuple[list[str], float]] = []
        for leg in trip["legs"]:
            shape = decode_polyline(leg["shape"], 6)
            leg_seg_times = [0.0] * max(0, len(shape) - 1)
            seg_len = [haversine_m(shape[i], shape[i + 1]) for i in range(len(shape) - 1)]
            for m in leg["maneuvers"]:
                begin, end = m["begin_shape_index"], m["end_shape_index"]
                span = sum(seg_len[begin:end])
                # Spread the maneuver's time over its segments in proportion to length.
                for i in range(begin, end):
                    share = seg_len[i] / span if span > 0 else 1 / max(1, end - begin)
                    leg_seg_times[i] = m["time"] * share
                roads.append((m.get("street_names") or [], m["length"] * 1000))
            if coords:  # legs share their joint vertex; its segments stay aligned
                shape = shape[1:]
            coords.extend(shape)
            seg_times.extend(leg_seg_times)
        seg_times = seg_times[: max(0, len(coords) - 1)]
        return build_from_segments(coords, seg_times, self.name, accumulate_roads(roads))
