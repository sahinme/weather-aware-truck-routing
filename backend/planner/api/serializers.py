"""Request validation. Responses are built by `presenters` (read-only, no round trip)."""

from __future__ import annotations

from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from ..services.geometry import decode_polyline, haversine_m

MAX_LOAD_LB = 80_000  # US federal gross limit; cargo can never exceed it
MAX_DEPARTURE_AHEAD = timedelta(days=7)  # forecast skill drops sharply beyond a week
DEPARTURE_GRACE = timedelta(hours=1)


class PointSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)
    label = serializers.CharField(required=False, allow_blank=True, max_length=200)


class DepartureLoadMixin(serializers.Serializer):
    departure_time = serializers.DateTimeField()
    load_weight_lb = serializers.FloatField(min_value=0, max_value=MAX_LOAD_LB)

    def validate_departure_time(self, value):
        if timezone.is_naive(value):
            raise serializers.ValidationError("Include a timezone offset (ISO 8601).")
        now = timezone.now()
        if value < now - DEPARTURE_GRACE:
            raise serializers.ValidationError("Departure time is in the past.")
        if value > now + MAX_DEPARTURE_AHEAD:
            raise serializers.ValidationError("Departure must be within the next 7 days.")
        return value


class PlanRequestSerializer(DepartureLoadMixin):
    origin = PointSerializer()
    destination = PointSerializer()
    sample_interval_mi = serializers.ChoiceField(choices=[10, 25, 50], default=25)
    apply_hos = serializers.BooleanField(default=True)

    def validate(self, attrs):
        o, d = attrs["origin"], attrs["destination"]
        if haversine_m((o["lat"], o["lon"]), (d["lat"], d["lon"])) < 1_000:
            raise serializers.ValidationError(
                {"destination": "Destination must be at least 1 km from the origin."}
            )
        return attrs


class HeatmapRequestSerializer(DepartureLoadMixin):
    corridor = serializers.ListField(
        child=serializers.CharField(max_length=60_000), min_length=1, max_length=5
    )

    def validate_corridor(self, value):
        lines = []
        for encoded in value:
            try:
                line = decode_polyline(encoded, 6)
            except (IndexError, ValueError) as exc:
                raise serializers.ValidationError("Invalid encoded polyline.") from exc
            if len(line) < 2 or any(abs(lat) > 90 or abs(lon) > 180 for lat, lon in line):
                raise serializers.ValidationError("Invalid encoded polyline.")
            lines.append(line)
        return lines


class GeocodeQuerySerializer(serializers.Serializer):
    q = serializers.CharField(min_length=2, max_length=120)
    limit = serializers.IntegerField(min_value=1, max_value=10, default=6)
