"""Small, dependency-free geodesy helpers (polyline codec, distances, interpolation)."""

from __future__ import annotations

import bisect
import math
from collections.abc import Sequence

LatLon = tuple[float, float]

EARTH_RADIUS_M = 6_371_008.8
METERS_PER_MILE = 1609.344


def decode_polyline(encoded: str, precision: int = 6) -> list[LatLon]:
    coords: list[LatLon] = []
    index = lat = lon = 0
    factor = 10**precision
    length = len(encoded)
    while index < length:
        for is_lon in (False, True):
            shift = result = 0
            while True:
                byte = ord(encoded[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            delta = ~(result >> 1) if result & 1 else result >> 1
            if is_lon:
                lon += delta
            else:
                lat += delta
        coords.append((lat / factor, lon / factor))
    return coords


def encode_polyline(coords: Sequence[LatLon], precision: int = 6) -> str:
    factor = 10**precision
    out: list[str] = []
    prev_lat = prev_lon = 0
    for lat, lon in coords:
        ilat, ilon = round(lat * factor), round(lon * factor)
        for delta in (ilat - prev_lat, ilon - prev_lon):
            value = ~(delta << 1) if delta < 0 else delta << 1
            while value >= 0x20:
                out.append(chr((0x20 | (value & 0x1F)) + 63))
                value >>= 5
            out.append(chr(value + 63))
        prev_lat, prev_lon = ilat, ilon
    return "".join(out)


def haversine_m(a: LatLon, b: LatLon) -> float:
    lat1, lon1 = math.radians(a[0]), math.radians(a[1])
    lat2, lon2 = math.radians(b[0]), math.radians(b[1])
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


def cumulative_distances(coords: Sequence[LatLon]) -> list[float]:
    total = 0.0
    out = [0.0]
    for i in range(1, len(coords)):
        total += haversine_m(coords[i - 1], coords[i])
        out.append(total)
    return out


def interpolate(values: Sequence[float], cum: Sequence[float], target: float) -> float:
    """Linear interpolation of a per-vertex series at a cumulative position."""
    if target <= cum[0]:
        return values[0]
    if target >= cum[-1]:
        return values[-1]
    i = bisect.bisect_right(cum, target)
    span = cum[i] - cum[i - 1]
    f = (target - cum[i - 1]) / span if span > 0 else 0.0
    return values[i - 1] + f * (values[i] - values[i - 1])


def point_at(coords: Sequence[LatLon], cum: Sequence[float], target: float) -> LatLon:
    if target <= 0:
        return coords[0]
    if target >= cum[-1]:
        return coords[-1]
    i = bisect.bisect_right(cum, target)
    span = cum[i] - cum[i - 1]
    f = (target - cum[i - 1]) / span if span > 0 else 0.0
    (lat1, lon1), (lat2, lon2) = coords[i - 1], coords[i]
    return (lat1 + f * (lat2 - lat1), lon1 + f * (lon2 - lon1))


def offset_point(origin: LatLon, bearing_deg: float, distance_m: float) -> LatLon:
    lat1, lon1 = math.radians(origin[0]), math.radians(origin[1])
    brng = math.radians(bearing_deg)
    d = distance_m / EARTH_RADIUS_M
    lat2 = math.asin(math.sin(lat1) * math.cos(d) + math.cos(lat1) * math.sin(d) * math.cos(brng))
    lon2 = lon1 + math.atan2(
        math.sin(brng) * math.sin(d) * math.cos(lat1),
        math.cos(d) - math.sin(lat1) * math.sin(lat2),
    )
    return (math.degrees(lat2), (math.degrees(lon2) + 540) % 360 - 180)


def initial_bearing(a: LatLon, b: LatLon) -> float:
    lat1, lat2 = math.radians(a[0]), math.radians(b[0])
    dlon = math.radians(b[1] - a[1])
    y = math.sin(dlon) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def simplify_indices(coords: Sequence[LatLon], tolerance_m: float) -> list[int]:
    """Douglas–Peucker (iterative) returning the indices of kept vertices.

    Distances use a local equirectangular projection, accurate to well under 1%
    at the tolerances used here (tens to hundreds of metres).
    """
    n = len(coords)
    if n <= 2:
        return list(range(n))
    mean_lat = math.radians(sum(c[0] for c in coords) / n)
    kx = math.cos(mean_lat) * math.pi / 180 * EARTH_RADIUS_M
    ky = math.pi / 180 * EARTH_RADIUS_M
    xy = [(lon * kx, lat * ky) for lat, lon in coords]
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    tol2 = tolerance_m * tolerance_m
    while stack:
        start, end = stack.pop()
        ax, ay = xy[start]
        bx, by = xy[end]
        dx, dy = bx - ax, by - ay
        seg2 = dx * dx + dy * dy
        best_i, best_d2 = -1, tol2
        for i in range(start + 1, end):
            px, py = xy[i]
            if seg2 == 0:
                d2 = (px - ax) ** 2 + (py - ay) ** 2
            else:
                t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg2))
                qx, qy = ax + t * dx, ay + t * dy
                d2 = (px - qx) ** 2 + (py - qy) ** 2
            if d2 > best_d2:
                best_i, best_d2 = i, d2
        if best_i >= 0:
            keep[best_i] = True
            stack.append((start, best_i))
            stack.append((best_i, end))
    return [i for i in range(n) if keep[i]]


def resample(coords: Sequence[LatLon], cum: Sequence[float], step_m: float) -> list[LatLon]:
    """Points every `step_m` metres along the line (plus the end point)."""
    total = cum[-1]
    count = max(1, math.ceil(total / step_m))
    return [point_at(coords, cum, min(total, k * step_m)) for k in range(count + 1)]
