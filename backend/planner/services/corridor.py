"""Weather heatmap along the trip corridor, 0–48 h after departure.

The corridor is a buffer around all route options, sampled on a grid that is
*uniform in Web-Mercator*. The frontend paints one pixel per cell into a small
canvas and stretches it over the grid's bounding box with linear filtering, which
gives a smooth field that lines up exactly with the map.

For each cell and each hour the response carries the raw drivers (wind, rain, snow)
and the continuous risk score from `domain.risk` (load rules included), quantised to
integers and laid out hour-major so the client can slice one frame without copying.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from ..domain.risk import assess
from .geometry import EARTH_RADIUS_M, METERS_PER_MILE, LatLon, cumulative_distances, resample
from .weather import WeatherService, floor_hour

HOURS = 48
TARGET_CELLS = 360
MIN_BUFFER_MI, MAX_BUFFER_MI = 30, 75
WORLD_M = 2 * math.pi * EARTH_RADIUS_M  # mercator world width at the equator


def merc_x(lon: float) -> float:
    return (lon + 180) / 360


def merc_y(lat: float) -> float:
    s = math.sin(math.radians(max(-85.0, min(85.0, lat))))
    return 0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)


def lon_of(x: float) -> float:
    return x * 360 - 180


def lat_of(y: float) -> float:
    return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y))))


@dataclass
class CorridorGrid:
    west: float
    north: float
    east: float
    south: float
    cols: int
    rows: int
    cells: list[int]  # flat indices (row * cols + col), row 0 at the north edge
    centers: list[LatLon]


def build_grid(lines: Sequence[Sequence[LatLon]], target_cells: int = TARGET_CELLS) -> CorridorGrid:
    lengths = [cumulative_distances(line) for line in lines]
    longest_m = max(c[-1] for c in lengths)
    buffer_m = min(
        max(longest_m * 0.05, MIN_BUFFER_MI * METERS_PER_MILE), MAX_BUFFER_MI * METERS_PER_MILE
    )
    mean_lat = sum(p[0] for line in lines for p in line) / sum(len(line) for line in lines)
    m_per_unit = WORLD_M * math.cos(math.radians(mean_lat))  # metres per mercator unit

    # Initial cell size from the corridor area (routes overlap, hence the 0.6 factor).
    area_m2 = sum(c[-1] for c in lengths) * 0.6 * 2 * buffer_m + math.pi * buffer_m**2
    cell_m = math.sqrt(area_m2 / target_cells)
    grid = None
    for _ in range(4):
        grid = _rasterise(lines, lengths, buffer_m, cell_m / m_per_unit)
        ratio = len(grid.cells) / target_cells
        if 0.75 <= ratio <= 1.25:
            break
        cell_m *= math.sqrt(ratio)
    assert grid is not None
    return grid


def _rasterise(
    lines: Sequence[Sequence[LatLon]],
    lengths: Sequence[Sequence[float]],
    buffer_m: float,
    cell: float,
) -> CorridorGrid:
    xs = [merc_x(p[1]) for line in lines for p in line]
    ys = [merc_y(p[0]) for line in lines for p in line]
    mean_lat = lat_of((min(ys) + max(ys)) / 2)
    pad = buffer_m / (WORLD_M * math.cos(math.radians(mean_lat))) + cell
    x0, x1 = min(xs) - pad, max(xs) + pad
    y0, y1 = min(ys) - pad, max(ys) + pad
    cols = max(2, math.ceil((x1 - x0) / cell))
    rows = max(2, math.ceil((y1 - y0) / cell))

    active: set[int] = set()
    step_m = max(1000.0, cell * WORLD_M * 0.3)
    for line, cum in zip(lines, lengths, strict=True):
        for lat, lon in resample(line, cum, step_m):
            cell_m = cell * WORLD_M * math.cos(math.radians(lat))
            r = buffer_m / cell_m  # buffer radius in cells at this latitude
            cx, cy = (merc_x(lon) - x0) / cell, (merc_y(lat) - y0) / cell
            for row in range(max(0, int(cy - r - 1)), min(rows, int(cy + r + 2))):
                for col in range(max(0, int(cx - r - 1)), min(cols, int(cx + r + 2))):
                    if (col + 0.5 - cx) ** 2 + (row + 0.5 - cy) ** 2 <= r * r:
                        active.add(row * cols + col)

    cells = sorted(active)
    centers = [
        (lat_of(y0 + (i // cols + 0.5) * cell), lon_of(x0 + (i % cols + 0.5) * cell)) for i in cells
    ]
    return CorridorGrid(
        west=lon_of(x0),
        north=lat_of(y0),
        east=lon_of(x0 + cols * cell),
        south=lat_of(y0 + rows * cell),
        cols=cols,
        rows=rows,
        cells=cells,
        centers=centers,
    )


@dataclass
class CorridorHeatmap:
    grid: CorridorGrid
    hours: list[int]  # unix seconds, hourly from floor(departure)
    risk: list[int]  # score * 50  (0–200); level = value // 50
    wind: list[int]  # mph
    rain: list[int]  # in/hr * 100
    snow: list[int]  # in/hr * 100


def build_heatmap(
    weather: WeatherService,
    lines: Sequence[Sequence[LatLon]],
    departure: datetime,
    load_weight_lb: float,
) -> CorridorHeatmap:
    grid = build_grid(lines)
    start = floor_hour(departure)
    end = start + timedelta(hours=HOURS)
    series = weather.series_for(grid.centers, start, end, snap_points=False)
    hours = [int((start + timedelta(hours=h)).timestamp()) for h in range(HOURS + 1)]

    risk: list[int] = []
    wind: list[int] = []
    rain: list[int] = []
    snow: list[int] = []
    for ts in hours:  # hour-major layout: frame h = values[h*n : (h+1)*n]
        for s in series:
            c = s.conditions_at(ts)
            # floor keeps `value // 50` equal to the categorical level
            risk.append(math.floor(assess(c, load_weight_lb).score * 50))
            wind.append(round(c.wind_mph))
            rain.append(round(c.rain_in_hr * 100))
            snow.append(round(c.snow_in_hr * 100))
    return CorridorHeatmap(grid, hours, risk, wind, rain, snow)
