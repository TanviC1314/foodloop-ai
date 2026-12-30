"""Request ids, what is logged, unforeseen failures and the figures an administrator sees."""

import json
import logging

import pytest

from app.core.logs import JsonFormatter
from app.core.metrics import metrics
from app.main import app


@pytest.fixture
def logged():
    """The application's log lines, as they would be written."""
    lines = []

    class Capture(logging.Handler):
        def emit(self, record):
            lines.append(JsonFormatter().format(record))

    handler = Capture()
    logger = logging.getLogger("foodloop")
    logger.addHandler(handler)
    yield lines
    logger.removeHandler(handler)


def requests(lines):
    return [e for e in map(json.loads, lines) if e["event"].startswith("request")]


def test_every_response_carries_an_id_and_a_supplied_one_is_kept(client):
    first = client.get("/api/v1/health").headers["X-Request-ID"]
    kept = client.get("/api/v1/health", headers={"X-Request-ID": "abcd-1234-efgh"})
    replaced = client.get("/api/v1/health", headers={"X-Request-ID": 'bad id"}'})

    assert len(first) == 16
    assert kept.headers["X-Request-ID"] == "abcd-1234-efgh"
    assert replaced.headers["X-Request-ID"] != 'bad id"}'


def test_the_log_has_the_route_and_user_but_nothing_typed(client, admin, logged):
    client.get("/api/v1/admin/users?q=someone@example.com", headers=admin)
    client.get("/api/v1/donations/12345/matches", headers=admin)

    first, second = requests(logged)
    assert first["route"] == "/api/v1/admin/users"
    assert first["status"] == 200 and isinstance(first["user_id"], int)
    assert second["route"] == "/api/v1/donations/{listing_id}/matches"
    assert "someone" not in "".join(logged) and "12345" not in "".join(logged)


def test_an_unforeseen_failure_is_answered_and_logged_without_its_message(client, logged):
    def fail():
        raise RuntimeError("password is hunter2")

    app.add_api_route("/test-only-crash", fail)
    try:
        response = client.get("/test-only-crash")
    finally:
        app.router.routes.pop()

    assert response.status_code == 500
    assert response.headers["X-Request-ID"] in response.json()["detail"]
    [entry] = requests(logged)
    assert entry["error"] == "RuntimeError" and entry["level"] == "error"
    assert any("fail" in frame for frame in entry["trace"])
    assert "hunter2" not in response.text + "".join(logged)


def test_an_administrator_sees_traffic_and_timings(client, admin, owner_with_business):
    owner = owner_with_business()
    metrics.reset()
    client.get("/api/v1/businesses/me", headers=owner)
    client.get("/api/v1/nothing-here")

    status = client.get("/api/v1/admin/system", headers=admin).json()

    assert status["requests"] == 2
    assert status["by_status"] == {"2xx": 1, "4xx": 1}
    assert status["median_ms"] >= 0 and status["p95_ms"] >= status["median_ms"]
    assert status["failing_routes"] == [] and status["database_ms"] >= 0
    assert client.get("/api/v1/admin/system", headers=owner).status_code == 403


def test_routine_health_checks_are_not_logged_at_the_usual_level(client, logged):
    client.get("/api/v1/health")

    assert requests(logged) == []
