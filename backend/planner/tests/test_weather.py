import json
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import pytest
import responses

from planner.services.http import UpstreamError
from planner.services.weather import HourlySeries, WeatherService, snap

from .conftest import DEPARTURE

T0 = int(DEPARTURE.timestamp())
URL = "https://api.open-meteo.com/v1/forecast"


def series():
    return HourlySeries(
        times=[T0, T0 + 3600, T0 + 7200],
        wind=[10.0, 30.0, 50.0],
        gust=[15.0, 35.0, 55.0],
        rain=[0.0, 0.2, 0.6],
        snow=[0.0, 0.0, 1.5],
        temp=[30.0, 31.0, 32.0],
        code=[0, 61, 73],
    )


def test_precipitation_uses_the_bucket_containing_the_eta():
    s = series()
    # 00:20 after T0 lies in (T0, T0+1h] -> bucket stamped T0+1h
    c = s.conditions_at(T0 + 1200)
    assert c.rain_in_hr == 0.2 and c.weather_code == 61
    assert s.conditions_at(T0 + 3600).rain_in_hr == 0.2  # boundary belongs to the bucket
    assert s.conditions_at(T0 + 3601).rain_in_hr == 0.6


def test_wind_is_interpolated_between_hours():
    c = series().conditions_at(T0 + 5400)  # half-way between 30 and 50 mph
    assert c.wind_mph == pytest.approx(40.0)
    assert c.gust_mph == pytest.approx(45.0)


def test_out_of_range_times_clamp():
    s = series()
    assert s.conditions_at(T0 - 999).wind_mph == 10.0
    assert s.conditions_at(T0 + 99_999).wind_mph == 50.0


def test_snap_to_grid():
    assert snap((41.8781, -87.6298)) == (41.9, -87.65)


def _payload(n):
    item = {
        "hourly": {
            "time": [T0, T0 + 3600],
            "wind_speed_10m": [None, 20.0],
            "wind_gusts_10m": [25.0, 30.0],
            "rain": [0.1, None],
            "showers": [0.05, 0.0],
            "snowfall": [0.0, 0.0],
            "temperature_2m": [33.0, 34.0],
            "weather_code": [61, 3],
        }
    }
    return [item] * n if n > 1 else item


@responses.activate
def test_batches_deduplicates_parses_and_caches():
    def callback(request):
        q = parse_qs(urlparse(request.url).query)
        n = len(q["latitude"][0].split(","))
        assert q["wind_speed_unit"] == ["mph"] and q["precipitation_unit"] == ["inch"]
        return 200, {}, json.dumps(_payload(n))

    responses.add_callback(responses.GET, URL, callback=callback)
    svc = WeatherService(base_url="https://api.open-meteo.com", api_key="")
    # 250 points, two of them identical after snapping -> 249 unique -> 3 batches of <=100
    points = [(30 + i * 0.1, -100.0) for i in range(249)] + [(30.001, -100.001)]
    out = svc.series_for(points, DEPARTURE, DEPARTURE + timedelta(hours=1))
    assert len(out) == 250 and len(responses.calls) == 3
    s = out[0]
    assert s.wind == [20.0, 20.0]  # leading null back-filled
    assert s.rain == pytest.approx([0.15, 0.0])  # rain + showers, null -> 0

    svc.series_for(points, DEPARTURE, DEPARTURE + timedelta(hours=1))
    assert len(responses.calls) == 3  # served from cache


@responses.activate
def test_upstream_error_is_raised():
    responses.add(responses.GET, URL, json={"error": True, "reason": "bad"}, status=400)
    svc = WeatherService(base_url="https://api.open-meteo.com", api_key="")
    with pytest.raises(UpstreamError):
        svc.series_for([(40.0, -100.0)], DEPARTURE, DEPARTURE + timedelta(hours=1))
