"""Uniform error envelope: {"error": {"code", "message", "fields"?}}."""

from __future__ import annotations

import logging

from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler

from ..services.http import UpstreamError

logger = logging.getLogger(__name__)


def api_exception_handler(exc, context):
    if isinstance(exc, UpstreamError):
        logger.warning("Upstream failure: %s", exc)
        return Response(
            {
                "error": {
                    "code": "upstream_unavailable",
                    "message": _upstream_message(exc),
                    "service": exc.service,
                }
            },
            status=status.HTTP_502_BAD_GATEWAY,
        )

    response = exception_handler(exc, context)
    if response is None:
        return None
    if isinstance(exc, ValidationError):
        response.data = {
            "error": {
                "code": "invalid_request",
                "message": "Please check the highlighted fields.",
                "fields": response.data,
            }
        }
    else:
        detail = (
            response.data.get("detail", "Request failed")
            if isinstance(response.data, dict)
            else "Request failed"
        )
        response.data = {
            "error": {"code": getattr(exc, "default_code", "error"), "message": str(detail)}
        }
    return response


def _upstream_message(exc: UpstreamError) -> str:
    if exc.service == "routing":
        return f"No truck route could be computed ({exc}). Try nearby points on a road."
    if exc.service == "open-meteo":
        return "The weather service is temporarily unavailable. Please retry in a minute."
    return f"A third-party service failed: {exc}."
