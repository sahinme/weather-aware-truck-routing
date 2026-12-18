"""Provider-agnostic route model and provider interface."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Protocol

from ..geometry import METERS_PER_MILE, LatLon, haversine_m


@dataclass(frozen=True)
class Vehicle:
    load_weight_lb: float
    tare_weight_lb: float = 35_000  # typical tractor + 53' dry van, empty

    @property
    def gross_weight_lb(self) -> float:
        return self.tare_weight_lb + self.load_weight_lb

    @property
    def gross_weight_tonnes(self) -> float:
        return self.gross_weight_lb * 0.45359237 / 1000


@dataclass
class RouteGeometry:
    """A drivable route: dense vertices with cumulative distance and *driving* time."""

    coords: list[LatLon]
    cum_dist_m: list[float]
    cum_drive_s: list[float]
    road_lengths_m: dict[str, float] = field(default_factory=dict)  # road name -> metres
    provider: str = ""

    @property
    def distance_m(self) -> float:
        return self.cum_dist_m[-1]

    @property
    def drive_s(self) -> float:
        return self.cum_drive_s[-1]

    def apply_speed_cap(self, max_mph: float) -> None:
        """Trucks are typically governed at 60–68 mph; car-calibrated providers are not."""
        max_mps = max_mph * METERS_PER_MILE / 3600
        out = [0.0]
        for i in range(1, len(self.coords)):
            seg_d = self.cum_dist_m[i] - self.cum_dist_m[i - 1]
            seg_t = self.cum_drive_s[i] - self.cum_drive_s[i - 1]
            out.append(out[-1] + max(seg_t, seg_d / max_mps))
        self.cum_drive_s = out

    def main_roads(self, limit: int = 2) -> list[str]:
        """Longest roads on the route, numbered highways first ("via I-80, I-76")."""
        ranked = sorted(self.road_lengths_m.items(), key=lambda kv: (not is_highway(kv[0]), -kv[1]))
        return [name for name, _ in ranked[:limit]]


class RoutingProvider(Protocol):
    name: str

    def supports(self, origin: LatLon, destination: LatLon) -> bool: ...

    def route(
        self, waypoints: list[LatLon], vehicle: Vehicle, alternatives: int
    ) -> list[RouteGeometry]: ...


def build_from_segments(
    coords: list[LatLon],
    seg_times: list[float],
    provider: str,
    road_lengths: dict[str, float] | None = None,
) -> RouteGeometry:
    """Assemble a RouteGeometry from vertices and per-segment travel times."""
    cum_d = [0.0]
    cum_t = [0.0]
    for i in range(1, len(coords)):
        cum_d.append(cum_d[-1] + haversine_m(coords[i - 1], coords[i]))
        cum_t.append(cum_t[-1] + max(0.0, seg_times[i - 1]))
    return RouteGeometry(coords, cum_d, cum_t, road_lengths or {}, provider)


_DIRECTION = re.compile(r"^(?:North|South|East|West|N|S|E|W)\s+", re.IGNORECASE)
_HIGHWAY = re.compile(r"^(?:I|US|[A-Z]{2})-\d")
_INTERSTATE = re.compile(r"^(?:I|Interstate)[\s-]*(\d+[A-Z]?)\b", re.IGNORECASE)
_US_ROUTE = re.compile(r"^(?:US|U\.S\.)[\s-]*(?:Highway|Hwy|Route)?[\s-]*(\d+[A-Z]?)\b", re.I)
_STATE_ROUTE = re.compile(r"^([A-Z]{2})[\s-]*(\d+[A-Z]?)\b")


def normalise_road_name(name: str) -> str:
    """'I 80 West' -> 'I-80', 'US 6 Business' -> 'US-6'; other names are kept as-is."""
    name = _DIRECTION.sub("", name.strip())
    if m := _INTERSTATE.match(name):
        return f"I-{m.group(1).upper()}"
    if m := _US_ROUTE.match(name):
        return f"US-{m.group(1).upper()}"
    if m := _STATE_ROUTE.match(name):
        return f"{m.group(1)}-{m.group(2)}"
    return name


def accumulate_roads(pairs: list[tuple[list[str], float]]) -> dict[str, float]:
    """Sum distance per normalised road name (first name of each step/maneuver)."""
    totals: dict[str, float] = defaultdict(float)
    for names, length_m in pairs:
        if names and names[0]:
            totals[normalise_road_name(names[0])] += length_m
    return dict(totals)


def is_highway(name: str) -> bool:
    return bool(_HIGHWAY.match(name))
