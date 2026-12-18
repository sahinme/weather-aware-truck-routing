"""Domain objects -> JSON-ready dicts (the public API contract, see README)."""

from __future__ import annotations

from datetime import UTC, datetime

from ..domain.risk import RiskLevel
from ..services.corridor import CorridorHeatmap
from ..services.geometry import METERS_PER_MILE, encode_polyline, simplify_indices
from ..services.planner import TRUCK_SPEED_CAP_MPH, Checkpoint, PlannedRoute, TripPlan

DISPLAY_TOLERANCE_M = 30  # visually lossless at street zoom, ~10x fewer vertices
CORRIDOR_TOLERANCE_M = 800  # heatmap corridor only needs the route's shape


def iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def present_plan(plan: TripPlan) -> dict:
    rec = plan.recommendation
    rank = {route_id: i + 1 for i, route_id in enumerate(rec.ranking)}
    return {
        "routes": [_route(r, rank[r.id], r.id == rec.recommended_id) for r in plan.routes],
        "recommendation": {
            "route_id": rec.recommended_id,
            "ranking": rec.ranking,
            "deciding_criterion": rec.deciding_criterion,
            "headline": rec.headline,
            "all_routes_blocked": rec.all_routes_blocked,
            "comparisons": [
                {"route_id": c.route_id, "criterion": c.criterion, "message": c.message}
                for c in rec.comparisons
            ],
        },
        "corridor": [
            encode_polyline(
                [
                    r.geometry.coords[i]
                    for i in simplify_indices(r.geometry.coords, CORRIDOR_TOLERANCE_M)
                ]
            )
            for r in plan.routes
        ],
        "meta": {
            "provider": plan.provider,
            "notes": plan.notes,
            "departure_time": iso(plan.request.departure),
            "load_weight_lb": plan.request.load_weight_lb,
            "sample_interval_mi": plan.request.sample_interval_mi,
            "apply_hos": plan.request.apply_hos,
            "truck_speed_cap_mph": TRUCK_SPEED_CAP_MPH,
            "generated_at": iso(datetime.now(UTC)),
        },
    }


def _route(route: PlannedRoute, rank: int, recommended: bool) -> dict:
    g = route.geometry
    timeline = _timeline(route)
    summary = route.summary
    assert summary is not None
    max_level = max((cp.risk.level for cp in route.checkpoints), default=RiskLevel.LOW)
    return {
        "id": route.id,
        "rank": rank,
        "recommended": recommended,
        "via": g.main_roads(2),
        "provider": g.provider,
        "distance_mi": round(route.distance_mi, 1),
        "drive_s": round(route.drive_s),
        "trip_s": round(route.trip_s),
        "departure": iso(route.departure),
        "arrival": iso(route.arrival),
        "geometry": encode_polyline([v[0] for v in timeline]),
        "vertex_miles": [round(v[1], 2) for v in timeline],
        "vertex_offsets_s": [round(v[2]) for v in timeline],
        "summary": {
            "miles_by_level": {level.key: round(summary.miles(level), 1) for level in RiskLevel},
            "avg_risk": round(summary.avg_risk, 3),
            "max_level": max_level.key,
        },
        "checkpoints": [_checkpoint(i, cp, route) for i, cp in enumerate(route.checkpoints)],
        "stops": [
            {
                "kind": s.kind,
                "mile": round(s.mile, 1),
                "lat": round(s.position[0], 5),
                "lon": round(s.position[1], 5),
                "start": iso(s.start),
                "end": iso(s.end),
            }
            for s in route.stops
        ],
    }


def _timeline(route: PlannedRoute) -> list[tuple[tuple[float, float], float, float]]:
    """Simplified line as (position, mile, seconds since departure) vertices.

    Each HOS stop is inserted as two vertices at the same place (stop start, stop end),
    so interpolating position on time keeps the truck parked during breaks and rests.
    """
    g = route.geometry
    out = [
        (g.coords[i], g.cum_dist_m[i] / METERS_PER_MILE, route.wall_offset_at_vertex(i))
        for i in simplify_indices(g.coords, DISPLAY_TOLERANCE_M)
    ]
    for stop in route.stops:
        start = (stop.start - route.departure).total_seconds()
        end = (stop.end - route.departure).total_seconds()
        at = next(k for k, v in enumerate(out) if v[1] > stop.mile)
        out[at:at] = [(stop.position, stop.mile, start), (stop.position, stop.mile, end)]
    return out


def _checkpoint(index: int, cp: Checkpoint, route: PlannedRoute) -> dict:
    c, r = cp.conditions, cp.risk
    return {
        "index": index,
        "mile": round(cp.mile, 1),
        "lat": round(cp.position[0], 5),
        "lon": round(cp.position[1], 5),
        "eta": iso(cp.eta),
        "eta_offset_s": round((cp.eta - route.departure).total_seconds()),
        "covers_mi": [round(cp.covers_from_mi, 2), round(cp.covers_to_mi, 2)],
        "weather": {
            "wind_mph": round(c.wind_mph, 1),
            "gust_mph": round(c.gust_mph, 1),
            "rain_in_hr": round(c.rain_in_hr, 3),
            "snow_in_hr": round(c.snow_in_hr, 3),
            "temperature_f": None if c.temperature_f is None else round(c.temperature_f),
            "weather_code": c.weather_code,
        },
        "risk": {
            "level": r.level.key,
            "score": r.score,
            "wind": r.wind_level.key,
            "rain": r.rain_level.key,
            "snow": r.snow_level.key,
            "load_rule_applied": r.load_rule_applied,
            "drivers": list(r.drivers),
            "reasons": list(r.reasons),
        },
    }


def present_heatmap(h: CorridorHeatmap) -> dict:
    g = h.grid
    return {
        "bounds": {"west": g.west, "north": g.north, "east": g.east, "south": g.south},
        "cols": g.cols,
        "rows": g.rows,
        "cells": g.cells,
        "hours": [iso(datetime.fromtimestamp(ts, UTC)) for ts in h.hours],
        "layers": {
            "risk": {"scale": 50, "values": h.risk},
            "wind": {"scale": 1, "values": h.wind},
            "rain": {"scale": 100, "values": h.rain},
            "snow": {"scale": 100, "values": h.snow},
        },
    }
