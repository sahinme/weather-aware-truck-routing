"""Shared HTTP session for upstream APIs: connection pooling, retries, timeouts."""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any

import requests
from django.conf import settings
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger(__name__)


class UpstreamError(Exception):
    """A third-party API (routing, weather, geocoding) failed or returned garbage."""

    def __init__(self, service: str, message: str, status: int | None = None):
        super().__init__(f"{service}: {message}")
        self.service = service
        self.status = status


@lru_cache(maxsize=1)
def session() -> requests.Session:
    s = requests.Session()
    retry = Retry(
        total=3,
        backoff_factor=0.6,
        status_forcelist=(429, 502, 503, 504),
        allowed_methods=frozenset({"GET", "POST"}),
        respect_retry_after_header=True,
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry, pool_connections=8, pool_maxsize=16)
    s.mount("https://", adapter)
    s.mount("http://", adapter)
    s.headers["User-Agent"] = settings.PLANNER["HTTP_USER_AGENT"]
    return s


def request_json(service: str, method: str, url: str, **kwargs: Any) -> Any:
    kwargs.setdefault("timeout", settings.PLANNER["HTTP_TIMEOUT_S"])
    try:
        response = session().request(method, url, **kwargs)
    except requests.RequestException as exc:
        logger.warning("%s request failed: %s", service, exc)
        raise UpstreamError(service, "unreachable") from exc
    try:
        payload = response.json()
    except ValueError as exc:
        raise UpstreamError(service, f"invalid response (HTTP {response.status_code})") from exc
    if response.status_code >= 400:
        detail = None
        if isinstance(payload, dict):
            detail = payload.get("error") or payload.get("message") or payload.get("reason")
        raise UpstreamError(
            service, str(detail or f"HTTP {response.status_code}"), status=response.status_code
        )
    return payload
