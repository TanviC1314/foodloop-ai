"""Give every request an id, log it, time it, and answer unforeseen failures."""

import logging
import re
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

from app.core.metrics import metrics

logger = logging.getLogger("foodloop.requests")

HEADER = "X-Request-ID"
# A proxy may supply its own id; anything that does not look like one is replaced.
_SAFE_ID = re.compile(r"[A-Za-z0-9-]{8,64}")
_QUIET = {"/api/v1/health"}  # polled every few seconds
_PREFIX = "/api/v1"


def _pattern(request: Request) -> str:
    """The route's pattern, not the address: no ids or search text."""
    path = getattr(request.scope.get("route"), "path", None)
    if path is None:
        return "unmatched"
    # A route can report its path without the prefix its router was mounted under.
    mounted = request.url.path.startswith(_PREFIX + "/") and not path.startswith(_PREFIX)
    return _PREFIX + path if mounted else path


def add_request_log(app: FastAPI) -> None:
    @app.middleware("http")
    async def log_request(request: Request, call_next) -> Response:
        supplied = request.headers.get(HEADER, "")
        request_id = supplied if _SAFE_ID.fullmatch(supplied) else uuid.uuid4().hex[:16]
        started = time.perf_counter()
        failure = None
        try:
            response = await call_next(request)
        except Exception as error:  # noqa: BLE001 - the last line of defence
            failure = error
            response = JSONResponse(
                {"detail": f"Something went wrong on the server. Reference: {request_id}"},
                status_code=500,
            )
        elapsed = (time.perf_counter() - started) * 1000

        route = _pattern(request)
        metrics.record(route, response.status_code, elapsed)
        fields = {
            "request_id": request_id,
            "method": request.method,
            "route": route,
            "status": response.status_code,
            "ms": round(elapsed, 1),
            "user_id": getattr(request.state, "user_id", None),
        }
        if failure:
            logger.error("request failed", exc_info=failure, extra={"fields": fields})
        else:
            level = (
                logging.DEBUG if route in _QUIET and response.status_code < 400 else logging.INFO
            )
            logger.log(level, "request", extra={"fields": fields})
        response.headers[HEADER] = request_id
        response.headers.setdefault("Cache-Control", "no-store")
        return response
