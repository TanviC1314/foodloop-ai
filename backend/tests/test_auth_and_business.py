from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import get_settings

CREDENTIALS = {"email": "owner@example.com", "password": "test-password-1"}
BUSINESS = {
    "name": "Corner Bakery",
    "business_type": "bakery",
    "address": "1 High Street",
    "city": "Pune",
}


def test_health_checks_the_database(client):
    assert client.get("/api/v1/health").json() == {"status": "ok"}


def test_register_login_and_fetch_current_user(client, register):
    register()

    login = client.post("/api/v1/auth/login", json={**CREDENTIALS, "email": "OWNER@example.com"})
    assert login.status_code == 200
    token = login.json()["access_token"]

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json()["email"] == "owner@example.com"
    assert "password_hash" not in me.json()


def test_duplicate_email_is_rejected_regardless_of_case(client, register):
    register()
    response = client.post(
        "/api/v1/auth/register",
        json={**CREDENTIALS, "email": "Owner@Example.com", "full_name": "Again"},
    )
    assert response.status_code == 409


def test_admin_cannot_be_self_registered(client):
    response = client.post(
        "/api/v1/auth/register", json={**CREDENTIALS, "full_name": "X", "role": "admin"}
    )
    assert response.status_code == 422


def test_wrong_password_and_unknown_email_look_the_same(client, register):
    register()
    wrong = client.post("/api/v1/auth/login", json={**CREDENTIALS, "password": "nope-nope"})
    unknown = client.post("/api/v1/auth/login", json={**CREDENTIALS, "email": "nobody@example.com"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_missing_and_expired_tokens_are_rejected(client, register):
    register()
    assert client.get("/api/v1/auth/me").status_code == 401

    expired = jwt.encode(
        {"sub": "1", "exp": datetime.now(UTC) - timedelta(minutes=1)},
        get_settings().jwt_secret,
        algorithm="HS256",
    )
    response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert response.status_code == 401


def test_owner_registers_and_updates_one_business(client, register):
    headers = register()
    assert client.get("/api/v1/businesses/me", headers=headers).status_code == 404

    assert client.post("/api/v1/businesses", headers=headers, json=BUSINESS).status_code == 201
    assert client.post("/api/v1/businesses", headers=headers, json=BUSINESS).status_code == 409

    updated = client.put(
        "/api/v1/businesses/me", headers=headers, json={**BUSINESS, "city": "Mumbai"}
    )
    assert updated.json()["city"] == "Mumbai"


def test_charity_cannot_register_a_business(client, register):
    headers = register("help@example.org", role="charity")
    assert client.post("/api/v1/businesses", headers=headers, json=BUSINESS).status_code == 403
