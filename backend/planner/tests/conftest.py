from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

import pytest
from django.core.cache import cache

from planner.domain.risk import Conditions
from planner.services.geometry import LatLon
from planner.services.routing.base import RouteGeometry, Vehicle, build_from_segments
from planner.services.weather import HourlySeries

DEPARTURE = datetime(2026, 1, 15, 6, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


def straight_route(
    a: LatLon, b: LatLon, mph: float = 60.0, steps: int = 200, provider: str = "fake", **roads
) -> RouteGeometry:
    coords = [
        (a[0] + (b[0] - a[0]) * i / steps, a[1] + (b[1] - a[1]) * i / steps)
        for i in range(steps + 1)
    ]
    probe = build_from_segments(coords, [0.0] * steps, provider)
    mps = mph * 1609.344 / 3600
    seg_times = [(probe.cum_dist_m[i + 1] - probe.cum_dist_m[i]) / mps for i in range(steps)]
    return build_from_segments(coords, seg_times, provider, roads or None)


class FakeProvider:
    """Returns pre-built routes; records calls for assertions."""

    def __init__(self, name="fake", routes=None, via=None, supports=True, error=None):
        self.name = name
        self._routes = routes or []
        self._via = via or (lambda waypoints: [])
        self._supports = supports
        self._error = error
        self.calls: list[list[LatLon]] = []

    def supports(self, origin, destination):
        return self._supports

    def route(self, waypoints, vehicle: Vehicle, alternatives: int):
        self.calls.append(waypoints)
        if self._error:
            raise self._error
        if len(waypoints) == 2:
            return list(self._routes)
        return self._via(waypoints)


class FakeWeather:
    """Weather as a function of (lat, lon, unix_ts) -> Conditions, hourly series."""

    def __init__(self, fn: Callable[[float, float, int], Conditions] | None = None):
        self.fn = fn or (lambda lat, lon, ts: Conditions(5, 8, 0, 0, 40, 0))
        self.requests: list[int] = []

    def series_for(self, points, start, end, snap_points=True):
        self.requests.append(len(points))
        t0 = int(start.replace(minute=0, second=0, microsecond=0).timestamp())
        t1 = int(end.timestamp()) + 3600
        times = list(range(t0, t1 + 1, 3600))
        out = []
        for lat, lon in points:
            cs = [self.fn(lat, lon, t) for t in times]
            out.append(
                HourlySeries(
                    times=times,
                    wind=[c.wind_mph for c in cs],
                    gust=[c.gust_mph for c in cs],
                    rain=[c.rain_in_hr for c in cs],
                    snow=[c.snow_in_hr for c in cs],
                    temp=[c.temperature_f for c in cs],
                    code=[c.weather_code for c in cs],
                )
            )
        return out
