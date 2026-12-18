from __future__ import annotations

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from ..services import container
from ..services.corridor import build_heatmap
from ..services.geocoding import search_places
from ..services.planner import TripRequest
from .presenters import present_heatmap, present_plan
from .serializers import GeocodeQuerySerializer, HeatmapRequestSerializer, PlanRequestSerializer


class PlanView(APIView):
    """POST /api/plan — three route options with checkpoints, risk and a recommendation."""

    def post(self, request: Request) -> Response:
        s = PlanRequestSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        data = s.validated_data
        trip = TripRequest(
            origin=(data["origin"]["lat"], data["origin"]["lon"]),
            destination=(data["destination"]["lat"], data["destination"]["lon"]),
            departure=data["departure_time"],
            load_weight_lb=data["load_weight_lb"],
            sample_interval_mi=int(data["sample_interval_mi"]),
            apply_hos=data["apply_hos"],
        )
        return Response(present_plan(container.trip_planner().plan(trip)))


class HeatmapView(APIView):
    """POST /api/heatmap — 0–48 h weather/risk grid along the trip corridor."""

    def post(self, request: Request) -> Response:
        s = HeatmapRequestSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        data = s.validated_data
        heatmap = build_heatmap(
            container.weather_service(),
            data["corridor"],
            data["departure_time"],
            data["load_weight_lb"],
        )
        return Response(present_heatmap(heatmap))


class GeocodeView(APIView):
    """GET /api/geocode?q=... — place suggestions for the origin/destination inputs."""

    def get(self, request: Request) -> Response:
        s = GeocodeQuerySerializer(data=request.query_params)
        s.is_valid(raise_exception=True)
        return Response(
            {"results": search_places(s.validated_data["q"], s.validated_data["limit"])}
        )


class HealthView(APIView):
    throttle_classes = ()

    def get(self, request: Request) -> Response:
        return Response({"status": "ok"})
