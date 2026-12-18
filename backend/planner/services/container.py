"""Composition root: wires providers once per process (swappable in tests)."""

from __future__ import annotations

from functools import lru_cache

from .planner import TripPlanner
from .routing.options import RouteOptionsService
from .routing.osrm import OsrmProvider
from .routing.valhalla import ValhallaProvider
from .weather import WeatherService


@lru_cache(maxsize=1)
def weather_service() -> WeatherService:
    return WeatherService()


@lru_cache(maxsize=1)
def trip_planner() -> TripPlanner:
    # Valhalla's truck costing first (truck-legal roads, weight limits); OSRM for long
    # hauls beyond Valhalla's public distance limit, or if Valhalla is unavailable.
    routing = RouteOptionsService([ValhallaProvider(), OsrmProvider()], count=3)
    return TripPlanner(routing, weather_service())
