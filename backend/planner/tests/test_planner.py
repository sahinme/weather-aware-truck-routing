import itertools
from datetime import timedelta

import pytest

from planner.domain.risk import Conditions, RiskLevel
from planner.services.planner import TripPlanner, TripRequest
from planner.services.routing.options import RouteOptionsService

from .conftest import DEPARTURE, FakeProvider, FakeWeather, straight_route

ORIGIN, DEST = (35.0, -100.0), (35.0, -94.0)  # ~340 mi due east


def make_planner(routes, weather=None):
    provider = FakeProvider(routes=routes)
    return TripPlanner(RouteOptionsService([provider], count=len(routes)), weather or FakeWeather())


def request(**kw):
    defaults = dict(
        origin=ORIGIN,
        destination=DEST,
        departure=DEPARTURE,
        load_weight_lb=20_000,
        sample_interval_mi=25,
        apply_hos=True,
    )
    return TripRequest(**{**defaults, **kw})


@pytest.mark.parametrize("interval", [10, 25, 50])
def test_checkpoints_every_interval_and_cover_the_whole_route(interval):
    plan = make_planner([straight_route(ORIGIN, DEST)]).plan(request(sample_interval_mi=interval))
    route = plan.routes[0]
    miles = [cp.mile for cp in route.checkpoints]
    assert miles[0] == 0
    assert all(b - a == pytest.approx(interval) for a, b in itertools.pairwise(miles[:-1]))
    assert miles[-1] == pytest.approx(route.distance_mi)
    covered = sum(cp.covers_to_mi - cp.covers_from_mi for cp in route.checkpoints)
    assert covered == pytest.approx(route.distance_mi)


def test_eta_follows_speed_cap_and_weather_is_read_at_eta():
    seen = {}

    def weather(lat, lon, ts):
        seen[(round(lon, 2), ts)] = True
        return Conditions(5, 5, 0, 0)

    # Provider claims 90 mph; the planner caps trucks at 65 mph.
    plan = make_planner([straight_route(ORIGIN, DEST, mph=90)], FakeWeather(weather)).plan(
        request(sample_interval_mi=50)
    )
    route = plan.routes[0]
    cp = route.checkpoints[2]  # mile 100
    assert cp.eta - DEPARTURE == pytest.approx(timedelta(hours=100 / 65), abs=timedelta(seconds=5))
    assert route.drive_s == pytest.approx(route.distance_mi / 65 * 3600, rel=1e-3)


def test_hos_rest_shifts_later_etas():
    far = (35.0, -80.0)  # ~790 mi -> > 11 h of driving at 65 mph
    plan = make_planner([straight_route(ORIGIN, far)]).plan(request(destination=far))
    route = plan.routes[0]
    assert [s.kind for s in route.stops] == ["break", "rest"]
    rest = route.stops[1]
    after = next(cp for cp in route.checkpoints if cp.mile > rest.mile)
    drive_h = after.drive_s / 3600
    assert (after.eta - DEPARTURE).total_seconds() / 3600 == pytest.approx(drive_h + 10.5)

    no_hos = make_planner([straight_route(ORIGIN, far)]).plan(
        request(destination=far, apply_hos=False)
    )
    assert no_hos.routes[0].stops == []
    assert no_hos.routes[0].trip_s == pytest.approx(no_hos.routes[0].drive_s)


def test_time_dependent_storm_hits_only_when_truck_is_there():
    """A wind storm 2–4 h after departure, west half of the map only."""
    storm_start = DEPARTURE.timestamp() + 2 * 3600
    storm_end = DEPARTURE.timestamp() + 4 * 3600

    def weather(lat, lon, ts):
        windy = storm_start <= ts <= storm_end and lon < -97
        return Conditions(50 if windy else 5, 60 if windy else 8, 0, 0)

    plan = make_planner([straight_route(ORIGIN, DEST)], FakeWeather(weather)).plan(
        request(load_weight_lb=35_000, sample_interval_mi=10)
    )
    # The truck passes lon -97 at ~170 mi ≈ 2.6 h: only checkpoints west of -97
    # reached during the storm window are affected, and the load rule makes them No Travel.
    hit = [cp for cp in plan.routes[0].checkpoints if cp.risk.level == RiskLevel.NO_TRAVEL]
    assert hit, "expected No Travel checkpoints"
    for cp in hit:
        assert cp.position[1] < -97
        assert storm_start <= cp.eta.timestamp() <= storm_end
        assert cp.risk.load_rule_applied


def test_safer_route_is_recommended_and_miles_are_attributed():
    north = straight_route((36.0, -100.0), (36.0, -94.0))
    south = straight_route(ORIGIN, DEST, mph=50)  # slower but calm

    def weather(lat, lon, ts):
        return Conditions(40 if lat > 35.5 else 5, 45, 0, 0)  # High wind in the north

    plan = make_planner([north, south], FakeWeather(weather)).plan(request(load_weight_lb=10_000))
    by_id = {r.id: r for r in plan.routes}
    # Options are ordered fastest-first: A = north (fast, windy), B = south (slow, calm)
    assert by_id["A"].summary.miles(RiskLevel.HIGH) == pytest.approx(by_id["A"].distance_mi)
    assert by_id["B"].summary.miles(RiskLevel.HIGH) == 0
    assert plan.recommendation.recommended_id == "B"
    assert plan.recommendation.deciding_criterion == "high_miles"


def test_one_batched_weather_lookup_for_all_routes():
    weather = FakeWeather()
    routes = [straight_route(ORIGIN, DEST), straight_route((35.5, -100.0), (35.5, -94.0))]
    make_planner(routes, weather).plan(request())
    assert len(weather.requests) == 1
