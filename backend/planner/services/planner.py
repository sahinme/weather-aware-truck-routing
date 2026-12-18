"""Trip planning pipeline: routes -> checkpoints -> ETAs -> weather -> risk -> ranking.

1. Route options     3 distinct truck routes (RouteOptionsService)
2. Speed cap         driving time per vertex, capped at the truck's governed speed
3. Duty schedule     HOS breaks/rests turn driving time into wall-clock time
4. Checkpoints       every N miles (+ destination), each with its own ETA
5. Weather           forecast *at the ETA* for every checkpoint (one batched lookup)
6. Risk              risk/load rules per checkpoint
7. Miles by risk     each checkpoint represents the stretch half-way to its neighbours
8. Recommendation    lexicographic ranking (fewest Severe miles, High miles, ...)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from ..domain.hos import DutySchedule, no_stops, plan_stops
from ..domain.recommendation import Recommendation, RouteRiskSummary, recommend
from ..domain.risk import Conditions, RiskAssessment, RiskLevel, assess
from .geometry import METERS_PER_MILE, LatLon, interpolate, point_at
from .routing.base import RouteGeometry, Vehicle
from .routing.options import RouteOptionsService
from .weather import WeatherService

TRUCK_SPEED_CAP_MPH = 65
ROUTE_IDS = ("A", "B", "C", "D", "E")


@dataclass(frozen=True)
class TripRequest:
    origin: LatLon
    destination: LatLon
    departure: datetime  # timezone-aware
    load_weight_lb: float
    sample_interval_mi: int
    apply_hos: bool = True


@dataclass
class Checkpoint:
    mile: float
    position: LatLon
    drive_s: float
    eta: datetime
    covers_from_mi: float
    covers_to_mi: float
    conditions: Conditions
    risk: RiskAssessment


@dataclass
class DutyStop:
    kind: str
    mile: float
    position: LatLon
    start: datetime
    end: datetime


@dataclass
class PlannedRoute:
    id: str
    geometry: RouteGeometry
    schedule: DutySchedule
    departure: datetime
    checkpoints: list[Checkpoint] = field(default_factory=list)
    stops: list[DutyStop] = field(default_factory=list)
    summary: RouteRiskSummary | None = None

    @property
    def distance_mi(self) -> float:
        return self.geometry.distance_m / METERS_PER_MILE

    @property
    def drive_s(self) -> float:
        return self.geometry.drive_s

    @property
    def trip_s(self) -> float:
        return self.schedule.wall_offset(self.geometry.drive_s)

    @property
    def arrival(self) -> datetime:
        return self.departure + timedelta(seconds=self.trip_s)

    def wall_offset_at_vertex(self, i: int) -> float:
        return self.schedule.wall_offset(self.geometry.cum_drive_s[i])


@dataclass
class TripPlan:
    request: TripRequest
    routes: list[PlannedRoute]
    recommendation: Recommendation
    provider: str
    notes: list[str]


class TripPlanner:
    def __init__(self, routing: RouteOptionsService, weather: WeatherService):
        self.routing = routing
        self.weather = weather

    def plan(self, req: TripRequest) -> TripPlan:
        vehicle = Vehicle(load_weight_lb=req.load_weight_lb)
        options = self.routing.get_options(req.origin, req.destination, vehicle)

        routes = []
        for route_id, geometry in zip(ROUTE_IDS, options.routes, strict=False):
            geometry.apply_speed_cap(TRUCK_SPEED_CAP_MPH)
            schedule = plan_stops(geometry.drive_s) if req.apply_hos else no_stops()
            planned = PlannedRoute(route_id, geometry, schedule, req.departure)
            planned.stops = _duty_stops(planned)
            routes.append(planned)

        drafts = {r.id: _checkpoint_drafts(r, req.sample_interval_mi) for r in routes}
        self._attach_weather(routes, drafts, req)
        for route in routes:
            route.summary = _summarise(route)

        recommendation = recommend([r.summary for r in routes if r.summary])
        return TripPlan(req, routes, recommendation, options.provider, options.notes)

    def _attach_weather(
        self, routes: list[PlannedRoute], drafts: dict[str, list[dict]], req: TripRequest
    ) -> None:
        flat = [(route, d) for route in routes for d in drafts[route.id]]
        if not flat:
            return
        last_eta = max(d["eta"] for _, d in flat)
        series = self.weather.series_for([d["position"] for _, d in flat], req.departure, last_eta)
        for (route, d), s in zip(flat, series, strict=True):
            conditions = s.conditions_at(d["eta"].timestamp())
            route.checkpoints.append(
                Checkpoint(conditions=conditions, risk=assess(conditions, req.load_weight_lb), **d)
            )


def _checkpoint_drafts(route: PlannedRoute, interval_mi: int) -> list[dict]:
    """Checkpoints at 0, N, 2N, ... miles plus the destination, each with its ETA."""
    g = route.geometry
    total_mi = route.distance_mi
    miles = [k * interval_mi for k in range(int(total_mi // interval_mi) + 1)]
    if total_mi - miles[-1] > 0.05:
        miles.append(total_mi)

    drafts = []
    for i, mile in enumerate(miles):
        dist_m = mile * METERS_PER_MILE
        drive_s = interpolate(g.cum_drive_s, g.cum_dist_m, dist_m)
        lo = 0.0 if i == 0 else (miles[i - 1] + mile) / 2
        hi = total_mi if i == len(miles) - 1 else (mile + miles[i + 1]) / 2
        drafts.append(
            {
                "mile": mile,
                "position": point_at(g.coords, g.cum_dist_m, dist_m),
                "drive_s": drive_s,
                "eta": route.departure + timedelta(seconds=route.schedule.wall_offset(drive_s)),
                "covers_from_mi": lo,
                "covers_to_mi": hi,
            }
        )
    return drafts


def _duty_stops(route: PlannedRoute) -> list[DutyStop]:
    g = route.geometry
    out = []
    for i, stop in enumerate(route.schedule.stops):
        dist_m = interpolate(g.cum_dist_m, g.cum_drive_s, stop.drive_offset_s)
        start = route.departure + timedelta(seconds=route.schedule.stop_wall_start(i))
        out.append(
            DutyStop(
                kind=stop.kind,
                mile=dist_m / METERS_PER_MILE,
                position=point_at(g.coords, g.cum_dist_m, dist_m),
                start=start,
                end=start + timedelta(seconds=stop.duration_s),
            )
        )
    return out


def _summarise(route: PlannedRoute) -> RouteRiskSummary:
    miles_by_level = {level: 0.0 for level in RiskLevel}
    for cp in route.checkpoints:
        miles_by_level[cp.risk.level] += cp.covers_to_mi - cp.covers_from_mi
    total = sum(miles_by_level.values())
    avg = sum(level * m for level, m in miles_by_level.items()) / total if total else 0.0
    return RouteRiskSummary(
        route_id=route.id,
        miles_by_level=miles_by_level,
        total_miles=total,
        avg_risk=avg,
        duration_s=route.trip_s,
    )
