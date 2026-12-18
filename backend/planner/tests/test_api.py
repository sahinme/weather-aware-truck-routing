import itertools
from datetime import UTC, datetime, timedelta

import pytest
from rest_framework.test import APIClient

from planner.domain.risk import Conditions
from planner.services import container
from planner.services.geometry import decode_polyline
from planner.services.http import UpstreamError
from planner.services.planner import TripPlanner
from planner.services.routing.options import RouteOptionsService

from .conftest import FakeProvider, FakeWeather, straight_route

ORIGIN = {"lat": 35.0, "lon": -100.0, "label": "Amarillo-ish"}
DEST = {"lat": 35.0, "lon": -94.0}


@pytest.fixture
def client(settings):
    settings.ALLOWED_HOSTS = ["testserver"]
    return APIClient()


@pytest.fixture
def fake_backend(monkeypatch):
    routes = [
        straight_route((35.0, -100.0), (35.0, -94.0)),
        straight_route((35.0, -100.0), (36.5, -94.0), mph=55),
        straight_route((35.0, -100.0), (33.5, -94.0), mph=50),
    ]
    weather = FakeWeather(lambda lat, lon, ts: Conditions(38 if lat > 35.2 else 5, 45, 0, 0))
    planner = TripPlanner(RouteOptionsService([FakeProvider(routes=routes)]), weather)
    monkeypatch.setattr(container, "trip_planner", lambda: planner)
    monkeypatch.setattr(container, "weather_service", lambda: weather)


def body(**kw):
    departure = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    return {
        "origin": ORIGIN,
        "destination": DEST,
        "departure_time": departure,
        "load_weight_lb": 42_000,
        "sample_interval_mi": 25,
        **kw,
    }


def test_plan_contract(client, fake_backend):
    res = client.post("/api/plan", body(), format="json")
    assert res.status_code == 200, res.json()
    data = res.json()
    assert len(data["routes"]) == 3
    route = data["routes"][0]
    assert {
        "id",
        "rank",
        "recommended",
        "via",
        "distance_mi",
        "trip_s",
        "arrival",
        "geometry",
        "vertex_miles",
        "vertex_offsets_s",
        "summary",
        "checkpoints",
        "stops",
    } <= set(route)
    assert len(decode_polyline(route["geometry"])) == len(route["vertex_miles"])
    cp = route["checkpoints"][1]
    assert cp["mile"] == 25 and cp["risk"]["level"] in {
        "low",
        "moderate",
        "high",
        "severe",
        "no_travel",
    }
    # 38 mph + 42,000 lb on the northern route -> Severe via the load rule
    north = next(r for r in data["routes"] if r["summary"]["miles_by_level"]["severe"] > 0)
    assert north["recommended"] is False
    assert data["recommendation"]["route_id"] != north["id"]
    assert sum(r["recommended"] for r in data["routes"]) == 1
    assert len(data["corridor"]) == 3


def test_heatmap_contract(client, fake_backend):
    plan = client.post("/api/plan", body(), format="json").json()
    res = client.post(
        "/api/heatmap",
        {
            "corridor": plan["corridor"],
            "departure_time": body()["departure_time"],
            "load_weight_lb": 42_000,
        },
        format="json",
    )
    assert res.status_code == 200
    data = res.json()
    n = len(data["cells"])
    assert len(data["hours"]) == 49
    assert len(data["layers"]["risk"]["values"]) == 49 * n


@pytest.mark.parametrize(
    ("override", "field"),
    [
        ({"departure_time": "2020-01-01T00:00:00Z"}, "departure_time"),
        ({"departure_time": "2030-01-01T00:00:00"}, "departure_time"),
        ({"load_weight_lb": -5}, "load_weight_lb"),
        ({"load_weight_lb": 120_000}, "load_weight_lb"),
        ({"sample_interval_mi": 30}, "sample_interval_mi"),
        ({"destination": ORIGIN}, "destination"),
        ({"origin": {"lat": 95, "lon": 0}}, "origin"),
    ],
)
def test_validation_errors_use_the_error_envelope(client, fake_backend, override, field):
    res = client.post("/api/plan", body(**override), format="json")
    assert res.status_code == 400
    err = res.json()["error"]
    assert err["code"] == "invalid_request" and field in err["fields"]


def test_upstream_failure_is_a_502(client, monkeypatch):
    failing = TripPlanner(
        RouteOptionsService([FakeProvider(error=UpstreamError("valhalla", "down"))]),
        FakeWeather(),
    )
    monkeypatch.setattr(container, "trip_planner", lambda: failing)
    res = client.post("/api/plan", body(), format="json")
    assert res.status_code == 502
    assert res.json()["error"]["code"] == "upstream_unavailable"


def test_invalid_corridor_is_rejected(client, fake_backend):
    res = client.post(
        "/api/heatmap",
        {"corridor": ["!!"], "load_weight_lb": 1, "departure_time": body()["departure_time"]},
        format="json",
    )
    assert res.status_code == 400


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_timeline_holds_position_through_hos_stops(client, monkeypatch):
    # ~1,000 mi at 60 mph: one 30-min break and one 10-h rest.
    route = straight_route((35.0, -104.0), (35.0, -86.5), steps=400)
    weather = FakeWeather()
    planner = TripPlanner(RouteOptionsService([FakeProvider(routes=[route])]), weather)
    monkeypatch.setattr(container, "trip_planner", lambda: planner)

    data = client.post("/api/plan", body(), format="json").json()
    plan = data["routes"][0]
    miles, offsets = plan["vertex_miles"], plan["vertex_offsets_s"]
    assert [s["kind"] for s in plan["stops"]] == ["break", "rest"]
    assert all(b >= a for a, b in itertools.pairwise(miles))
    assert all(b >= a for a, b in itertools.pairwise(offsets))
    assert offsets[-1] == pytest.approx(plan["trip_s"], abs=1)

    # Each stop is a zero-length, stop-long hold in the timeline.
    for stop in plan["stops"]:
        length = (
            datetime.fromisoformat(stop["end"]) - datetime.fromisoformat(stop["start"])
        ).total_seconds()
        holds = [
            (offsets[i + 1] - offsets[i])
            for i in range(len(miles) - 1)
            if miles[i + 1] == miles[i] and offsets[i + 1] > offsets[i]
        ]
        assert any(h == pytest.approx(length, abs=1) for h in holds)


def test_health_probe_ignores_the_host_header(settings):
    settings.ALLOWED_HOSTS = ["example.com"]
    res = APIClient().get("/api/health", HTTP_HOST="10.0.0.7")
    assert res.status_code == 200
    assert APIClient().get("/api/geocode?q=x", HTTP_HOST="10.0.0.7").status_code == 400
