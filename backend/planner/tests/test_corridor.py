import pytest

from planner.domain.risk import Conditions
from planner.services.corridor import HOURS, build_grid, build_heatmap, lat_of, merc_y
from planner.services.geometry import haversine_m

from .conftest import DEPARTURE, FakeWeather

LINE = [(35.0, -100.0), (35.0, -94.0)]


def test_mercator_roundtrip():
    for lat in (-60.0, 0.0, 35.0, 49.5):
        assert lat_of(merc_y(lat)) == pytest.approx(lat)


def test_grid_covers_the_corridor_and_respects_target_size():
    grid = build_grid([LINE], target_cells=300)
    assert 0.6 * 300 <= len(grid.cells) <= 1.4 * 300
    assert grid.west < -100 < -94 < grid.east and grid.south < 35 < grid.north
    # every cell centre is within buffer (30 mi minimum here) + one cell of the route
    for lat, lon in grid.centers:
        nearest = min(haversine_m((lat, lon), (35.0, x / 10)) for x in range(-1000, -939))
        assert nearest < 60 * 1609
    # and the route itself is covered
    assert any(abs(lat - 35.0) < 0.3 and abs(lon + 97) < 0.3 for lat, lon in grid.centers)


def test_heatmap_layout_is_hour_major_with_quantised_values():
    start = DEPARTURE.timestamp()

    def weather(lat, lon, ts):
        hour = (ts - start) / 3600
        return Conditions(
            wind_mph=40 if hour >= 10 else 5, gust_mph=0, rain_in_hr=0.3, snow_in_hr=0.0
        )

    h = build_heatmap(FakeWeather(weather), [LINE], DEPARTURE, load_weight_lb=45_000)
    n = len(h.grid.cells)
    assert len(h.hours) == HOURS + 1
    assert len(h.risk) == len(h.wind) == len(h.rain) == (HOURS + 1) * n
    # hour 0: rain 0.30 in/hr -> High (2.x); hour 10: 40 mph + 45k lb -> Severe (3.x)
    assert h.risk[0] // 50 == 2
    assert h.risk[10 * n] // 50 == 3
    assert h.wind[10 * n] == 40 and h.rain[0] == 30
