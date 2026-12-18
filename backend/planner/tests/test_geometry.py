import pytest

from planner.services.geometry import (
    cumulative_distances,
    decode_polyline,
    encode_polyline,
    haversine_m,
    interpolate,
    point_at,
    resample,
    simplify_indices,
)


def flat(points):
    return [v for p in points for v in p]


LINE = [(41.8781, -87.6298), (41.0, -90.0), (40.5, -95.123456), (39.7392, -104.9903)]


def test_polyline_roundtrip():
    assert flat(decode_polyline(encode_polyline(LINE))) == pytest.approx(flat(LINE), abs=1e-6)


def test_known_polyline5_vector():
    # Google's reference example
    decoded = decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@", 5)
    assert flat(decoded) == pytest.approx(
        flat([(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)])
    )


def test_haversine_chicago_denver():
    assert haversine_m(LINE[0], LINE[-1]) / 1000 == pytest.approx(1475, rel=0.01)


def test_interpolate_and_point_at():
    coords = [(0.0, 0.0), (0.0, 1.0)]
    cum = cumulative_distances(coords)
    assert interpolate([0.0, 100.0], cum, cum[-1] / 4) == pytest.approx(25.0)
    assert point_at(coords, cum, cum[-1] / 2) == pytest.approx((0.0, 0.5))
    assert point_at(coords, cum, -5) == coords[0]
    assert point_at(coords, cum, cum[-1] * 2) == coords[-1]


def test_simplify_keeps_endpoints_and_drops_collinear_points():
    straight = [(0.0, i * 0.001) for i in range(100)]
    assert simplify_indices(straight, 10) == [0, 99]
    assert simplify_indices(LINE, 1) == [0, 1, 2, 3]


def test_resample_spacing():
    coords = [(0.0, 0.0), (0.0, 1.0)]
    pts = resample(coords, cumulative_distances(coords), 10_000)
    assert len(pts) == 13  # ~111 km / 10 km, plus end point
    assert pts[-1] == coords[-1]
