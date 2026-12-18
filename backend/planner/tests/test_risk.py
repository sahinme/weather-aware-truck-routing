import math

import pytest

from planner.domain.risk import (
    RAIN,
    SNOW,
    WIND,
    Conditions,
    RiskLevel,
    assess,
    wind_level_for_load,
)

L, M, H, S, N = (
    RiskLevel.LOW,
    RiskLevel.MODERATE,
    RiskLevel.HIGH,
    RiskLevel.SEVERE,
    RiskLevel.NO_TRAVEL,
)


def cond(wind=0.0, rain=0.0, snow=0.0):
    return Conditions(wind_mph=wind, gust_mph=wind, rain_in_hr=rain, snow_in_hr=snow)


@pytest.mark.parametrize(
    ("mph", "level"),
    [
        (0, L),
        (24.9, L),
        (25, M),
        (34.9, M),
        (35, H),
        (44.9, H),
        (45, S),
        (54.9, S),
        (55, N),
        (80, N),
    ],
)
def test_wind_bands(mph, level):
    assert WIND.classify(mph) == level


@pytest.mark.parametrize(
    ("inches", "level"),
    [
        (0, L),
        (0.099, L),
        (0.10, M),
        (0.249, M),
        (0.25, H),
        (0.499, H),
        (0.50, S),
        (1.00, S),
        (1.001, N),
    ],
)
def test_rain_bands(inches, level):
    assert RAIN.classify(inches) == level


@pytest.mark.parametrize(
    ("inches", "level"),
    [(0, L), (0.49, L), (0.5, M), (0.99, M), (1.0, H), (1.99, H), (2.0, S), (3.0, S), (3.01, N)],
)
def test_snow_bands(inches, level):
    assert SNOW.classify(inches) == level


@pytest.mark.parametrize(
    ("mph", "load", "level", "applied"),
    [
        # ≥55 mph -> No Travel for any load
        (55, 0, N, False),
        (60, 50_000, N, False),
        # 45–54 mph + >30,000 lb -> No Travel (strictly greater than)
        (45, 30_000, S, False),
        (45, 30_001, N, True),
        (54.9, 45_000, N, True),
        # 35–44 mph + >40,000 lb -> Severe
        (35, 40_000, H, False),
        (35, 40_001, S, True),
        (44.9, 79_000, S, True),
        # below 35 mph heavy loads are not escalated
        (34.9, 79_000, M, False),
    ],
)
def test_load_rules(mph, load, level, applied):
    assert wind_level_for_load(mph, load) == (level, applied)


def test_overall_level_is_worst_factor_and_reports_drivers():
    a = assess(cond(wind=30, rain=0.3, snow=0.6), load_lb=10_000)
    assert a.level == H
    assert a.drivers == ("rain",)
    assert a.wind_level == M and a.snow_level == M


def test_ties_list_every_driver():
    a = assess(cond(wind=36, rain=0.3), load_lb=0)
    assert a.level == H
    assert a.drivers == ("wind", "rain")


def test_load_rule_reason_is_explained():
    a = assess(cond(wind=38), load_lb=42_000)
    assert a.level == S and a.load_rule_applied
    assert "42,000 lb" in a.reasons[0] and "Severe" in a.reasons[0]


def test_calm_weather_is_low_with_no_reasons():
    a = assess(cond(wind=5), load_lb=45_000)
    assert a.level == L and a.drivers == () and a.reasons == ()


@pytest.mark.parametrize("load", [0, 35_000, 45_000])
def test_score_is_consistent_with_level(load):
    """floor(score) must equal the categorical level everywhere (heatmap relies on it)."""
    for i in range(0, 700):
        wind = i * 0.1
        rain = i * 0.002
        snow = i * 0.006
        a = assess(cond(wind, rain, snow), load)
        assert math.floor(a.score) == a.level, (wind, rain, snow, load, a)
