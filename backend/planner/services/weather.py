"""Hourly forecasts from Open-Meteo, batched, de-duplicated and cached.

Time semantics (Open-Meteo hourly data):
* ``rain``, ``showers`` and ``snowfall`` at timestamp T are the *preceding hour's* sum
  (T-1h, T], so a truck at 14:20 meets the precipitation of the bucket stamped 15:00.
* ``wind_speed_10m`` / ``wind_gusts_10m`` are instantaneous values at T, so they are
  linearly interpolated between the surrounding hours.

Locations are snapped to a 0.05° grid (~3.5 mi), about the native resolution of the
underlying HRRR/GFS models, so near-identical points from overlapping routes, and
repeat requests, share one forecast.
"""

from __future__ import annotations

import bisect
import logging
import math
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.conf import settings
from django.core.cache import cache

from ..domain.risk import Conditions
from .geometry import LatLon
from .http import UpstreamError, request_json

logger = logging.getLogger(__name__)

GRID_DEG = 0.05
BATCH_SIZE = 100
MAX_PARALLEL = 4
CACHE_TTL_S = 30 * 60
HOURLY_VARS = (
    "wind_speed_10m",
    "wind_gusts_10m",
    "rain",
    "showers",
    "snowfall",
    "temperature_2m",
    "weather_code",
)


@dataclass
class HourlySeries:
    times: list[int]  # unix seconds (UTC), hourly
    wind: list[float]
    gust: list[float]
    rain: list[float]  # rain + showers, in/hr (liquid)
    snow: list[float]  # snowfall, in/hr
    temp: list[float | None]
    code: list[int | None]

    def conditions_at(self, ts: float) -> Conditions:
        times = self.times
        # Precipitation: the bucket whose (T-1h, T] interval contains ts.
        p = min(max(bisect.bisect_left(times, ts), 0), len(times) - 1)
        # Wind: linear interpolation between the bracketing instants.
        j = bisect.bisect_right(times, ts)
        if j <= 0:
            wind, gust, k = self.wind[0], self.gust[0], 0
        elif j >= len(times):
            wind, gust, k = self.wind[-1], self.gust[-1], len(times) - 1
        else:
            f = (ts - times[j - 1]) / (times[j] - times[j - 1])
            wind = self.wind[j - 1] + f * (self.wind[j] - self.wind[j - 1])
            gust = self.gust[j - 1] + f * (self.gust[j] - self.gust[j - 1])
            k = j - 1 if f < 0.5 else j
        return Conditions(
            wind_mph=wind,
            gust_mph=gust,
            rain_in_hr=self.rain[p],
            snow_in_hr=self.snow[p],
            temperature_f=self.temp[k],
            weather_code=self.code[p],
        )

    def hour_index(self, ts: int) -> int:
        return bisect.bisect_left(self.times, ts)


def snap(point: LatLon) -> LatLon:
    return (
        round(round(point[0] / GRID_DEG) * GRID_DEG, 4),
        round(round(point[1] / GRID_DEG) * GRID_DEG, 4),
    )


def floor_hour(dt: datetime) -> datetime:
    return dt.replace(minute=0, second=0, microsecond=0)


def ceil_hour(dt: datetime) -> datetime:
    floored = floor_hour(dt)
    return floored if floored == dt else floored + timedelta(hours=1)


class WeatherService:
    def __init__(self, base_url: str | None = None, api_key: str | None = None):
        cfg = settings.PLANNER
        self.api_key = api_key if api_key is not None else cfg["OPEN_METEO_API_KEY"]
        default = "https://customer-api.open-meteo.com" if self.api_key else cfg["OPEN_METEO_URL"]
        self.base_url = (base_url or default).rstrip("/")

    def series_for(
        self, points: Sequence[LatLon], start: datetime, end: datetime, snap_points: bool = True
    ) -> list[HourlySeries]:
        """Hourly series covering [floor(start), ceil(end)] for every point, in input order."""
        start_h, end_h = floor_hour(start), ceil_hour(end)
        window = (int(start_h.timestamp()), int(end_h.timestamp()))
        keys = [snap(p) if snap_points else (round(p[0], 4), round(p[1], 4)) for p in points]

        unique = list(dict.fromkeys(keys))
        cache_keys = {k: f"wx:v1:{k[0]}:{k[1]}:{window[0]}:{window[1]}" for k in unique}
        found = cache.get_many(list(cache_keys.values()))
        result: dict[LatLon, HourlySeries] = {
            k: found[ck] for k, ck in cache_keys.items() if ck in found
        }
        missing = [k for k in unique if k not in result]
        if missing:
            fetched = self._fetch(missing, start_h, end_h)
            cache.set_many({cache_keys[k]: s for k, s in fetched.items()}, CACHE_TTL_S)
            result.update(fetched)
        logger.info(
            "weather: %d points, %d unique, %d fetched", len(points), len(unique), len(missing)
        )
        return [result[k] for k in keys]

    def _fetch(
        self, points: list[LatLon], start: datetime, end: datetime
    ) -> dict[LatLon, HourlySeries]:
        batches = [points[i : i + BATCH_SIZE] for i in range(0, len(points), BATCH_SIZE)]
        with ThreadPoolExecutor(max_workers=min(MAX_PARALLEL, len(batches))) as pool:
            results = list(pool.map(lambda b: self._fetch_batch(b, start, end), batches))
        merged: dict[LatLon, HourlySeries] = {}
        for batch, series in zip(batches, results, strict=True):
            merged.update(zip(batch, series, strict=True))
        return merged

    def _fetch_batch(
        self, points: list[LatLon], start: datetime, end: datetime
    ) -> list[HourlySeries]:
        params = {
            "latitude": ",".join(f"{p[0]:.4f}" for p in points),
            "longitude": ",".join(f"{p[1]:.4f}" for p in points),
            "hourly": ",".join(HOURLY_VARS),
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "temperature_unit": "fahrenheit",
            "timezone": "GMT",
            "timeformat": "unixtime",
            "start_hour": start.strftime("%Y-%m-%dT%H:%M"),
            "end_hour": end.strftime("%Y-%m-%dT%H:%M"),
        }
        if self.api_key:
            params["apikey"] = self.api_key
        payload = request_json("open-meteo", "GET", f"{self.base_url}/v1/forecast", params=params)
        items = payload if isinstance(payload, list) else [payload]
        if len(items) != len(points):
            raise UpstreamError("open-meteo", "location count mismatch")
        return [_parse(item) for item in items]


def _parse(item: dict) -> HourlySeries:
    h = item.get("hourly")
    if not h or not h.get("time"):
        raise UpstreamError("open-meteo", "forecast unavailable for the requested window")
    rain = [_num(r) + _num(s) for r, s in zip(h["rain"], h["showers"], strict=True)]
    return HourlySeries(
        times=[int(t) for t in h["time"]],
        wind=_fill(h["wind_speed_10m"]),
        gust=_fill(h["wind_gusts_10m"]),
        rain=rain,
        snow=[_num(v) for v in h["snowfall"]],
        temp=list(h["temperature_2m"]),
        code=list(h["weather_code"]),
    )


def _num(v: float | None) -> float:
    return 0.0 if v is None or (isinstance(v, float) and math.isnan(v)) else float(v)


def _fill(values: list[float | None]) -> list[float]:
    """Forward/back-fill the occasional null at the edge of a model's horizon."""
    out: list[float | None] = list(values)
    last = next((v for v in out if v is not None), 0.0)
    for i, v in enumerate(out):
        if v is None:
            out[i] = last
        else:
            last = v
    return [float(v) for v in out]  # type: ignore[arg-type]
