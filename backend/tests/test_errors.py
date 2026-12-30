"""Bad input gets an explanation, not a server error."""

import pytest
from sqlalchemy.exc import DataError, IntegrityError, OperationalError

from app.main import app

PRODUCT = {"name": "Loaf", "category": "bakery", "unit": "unit", "unit_price": "3"}


def send(client, headers, raw: bytes):
    return client.post(
        "/api/v1/products",
        headers={**headers, "Content-Type": "application/json"},
        content=raw,
    )


@pytest.mark.parametrize("name", [r"a\u0000b", r"\ud800"])
def test_text_that_cannot_be_stored_is_refused(client, owner_with_business, name):
    headers = owner_with_business()
    body = f'{{"name":"{name}","category":"bakery","unit":"unit","unit_price":"3"}}'

    response = send(client, headers, body.encode())

    assert response.status_code == 422
    [problem] = response.json()["detail"]
    assert problem["loc"] == ["body", "name"]
    assert "cannot be stored" in problem["msg"]


def test_a_rejected_password_is_not_sent_back(client):
    body = {"email": "a@example.com", "password": "secret1", "full_name": "A", "role": "owner"}

    response = client.post("/api/v1/auth/register", json=body)

    assert response.status_code == 422
    assert "secret1" not in response.text
    assert set(response.json()["detail"][0]) == {"loc", "msg", "type"}


@pytest.mark.parametrize(
    ("failure", "status"),
    [(DataError, 422), (IntegrityError, 409), (OperationalError, 503)],
)
def test_a_database_refusal_is_explained_and_shows_nothing_of_the_query(client, failure, status):
    def fail():
        raise failure("SELECT secret FROM users", {"value": "private"}, Exception("boom"))

    app.add_api_route("/test-only-failure", fail)
    try:
        response = client.get("/test-only-failure")
    finally:
        app.router.routes.pop()

    assert response.status_code == status
    assert "secret" not in response.text and "private" not in response.text


def test_an_id_too_large_for_the_database_is_not_a_server_error(client, owner_with_business):
    headers = owner_with_business()

    response = client.get("/api/v1/donations/99999999999999999999", headers=headers)

    # PostgreSQL refuses the number; SQLite simply finds nothing.
    assert response.status_code in (404, 422)
