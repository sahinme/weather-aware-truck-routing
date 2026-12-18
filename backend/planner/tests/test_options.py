import pytest

from planner.services.http import UpstreamError
from planner.services.routing.base import Vehicle, build_from_segments, normalise_road_name
from planner.services.routing.options import RouteOptionsService, overlap

from .conftest import FakeProvider, straight_route

A, B = (35.0, -100.0), (35.0, -94.0)
VEHICLE = Vehicle(20_000)


def via_route(waypoints):
    origin, via, dest = waypoints
    first = straight_route(origin, via, steps=100)
    second = straight_route(via, dest, steps=100)
    coords = first.coords + second.coords[1:]
    seg = [first.cum_drive_s[i + 1] - first.cum_drive_s[i] for i in range(100)] + [
        second.cum_drive_s[i + 1] - second.cum_drive_s[i] for i in range(100)
    ]
    return [build_from_segments(coords, seg, "fake")]


def test_fills_up_to_three_with_via_routes():
    provider = FakeProvider(routes=[straight_route(A, B)], via=via_route)
    options = RouteOptionsService([provider]).get_options(A, B, VEHICLE)
    assert len(options.routes) == 3
    assert options.notes == []
    # ordered fastest first, all mutually distinct
    assert options.routes[0].drive_s <= options.routes[1].drive_s <= options.routes[2].drive_s
    for i, a in enumerate(options.routes):
        for b in options.routes[i + 1 :]:
            assert overlap(a, b) < 0.8


def test_duplicates_are_dropped():
    same = straight_route(A, B)
    provider = FakeProvider(routes=[same, straight_route(A, B)], via=lambda w: [])
    options = RouteOptionsService([provider]).get_options(A, B, VEHICLE)
    assert len(options.routes) == 1
    assert "Only 1" in options.notes[0]


def test_unreasonable_detours_are_rejected():
    slow = straight_route((37.0, -100.0), (37.0, -94.0), mph=20)  # 3x slower
    provider = FakeProvider(routes=[straight_route(A, B), slow], via=lambda w: [])
    options = RouteOptionsService([provider]).get_options(A, B, VEHICLE)
    assert len(options.routes) == 1


def test_falls_back_to_next_provider_on_failure():
    broken = FakeProvider("primary", error=UpstreamError("primary", "down"))
    backup = FakeProvider("backup", routes=[straight_route(A, B)], via=via_route)
    options = RouteOptionsService([broken, backup]).get_options(A, B, VEHICLE)
    assert options.provider == "backup" and len(options.routes) == 3
    assert any("unavailable" in n for n in options.notes)


def test_skips_provider_that_does_not_support_distance():
    limited = FakeProvider("limited", supports=False)
    backup = FakeProvider("backup", routes=[straight_route(A, B)], via=via_route)
    RouteOptionsService([limited, backup]).get_options(A, B, VEHICLE)
    assert limited.calls == []


def test_all_providers_failing_raises():
    broken = FakeProvider(error=UpstreamError("x", "down"))
    with pytest.raises(UpstreamError):
        RouteOptionsService([broken]).get_options(A, B, VEHICLE)


def test_results_are_cached():
    provider = FakeProvider(routes=[straight_route(A, B)], via=via_route)
    service = RouteOptionsService([provider])
    service.get_options(A, B, VEHICLE)
    calls = len(provider.calls)
    service.get_options(A, B, VEHICLE)
    assert len(provider.calls) == calls


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("I 80 West", "I-80"),
        ("South Interstate 45", "I-45"),
        ("US 6 Business", "US-6"),
        ("TX 249", "TX-249"),
        ("Main Street", "Main Street"),
        ("NE 10th Street", "NE 10th Street"),
    ],
)
def test_road_names(raw, expected):
    assert normalise_road_name(raw) == expected
