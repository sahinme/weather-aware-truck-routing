"""Place search for the origin/destination inputs (Photon, OpenStreetMap data)."""

from __future__ import annotations

import hashlib

from django.conf import settings
from django.core.cache import cache

from .http import request_json

# Spotter operates in North America; keep suggestions there.
NORTH_AMERICA_BBOX = "-170,14,-50,72"
CACHE_TTL_S = 24 * 3600


def search_places(query: str, limit: int = 6) -> list[dict]:
    query = " ".join(query.split())
    key = "geo:v1:" + hashlib.sha1(f"{query.lower()}:{limit}".encode()).hexdigest()
    if (hit := cache.get(key)) is not None:
        return hit

    payload = request_json(
        "photon",
        "GET",
        f"{settings.PLANNER['PHOTON_URL'].rstrip('/')}/api/",
        params={"q": query, "limit": limit, "lang": "en", "bbox": NORTH_AMERICA_BBOX},
    )
    places, seen = [], set()
    for feature in payload.get("features", []):
        props = feature.get("properties", {})
        lon, lat = feature["geometry"]["coordinates"][:2]
        label = _label(props)
        if not label or label in seen:
            continue
        seen.add(label)
        places.append(
            {
                "label": label,
                "lat": round(lat, 6),
                "lon": round(lon, 6),
                "kind": props.get("type") or props.get("osm_value") or "place",
            }
        )
    cache.set(key, places, CACHE_TTL_S)
    return places


def _label(props: dict) -> str:
    name = props.get("name") or ""
    street = " ".join(filter(None, [props.get("housenumber"), props.get("street")]))
    parts = [
        name or street,
        props.get("city"),
        props.get("state"),
        props.get("countrycode", "").upper() or None,
    ]
    out: list[str] = []
    for part in parts:
        if part and part not in out:
            out.append(part)
    return ", ".join(out)
