"""Matching takes account of what a charity has already booked and done, through the API."""

from datetime import UTC, datetime, time, timedelta

import pytest

from app.core import clock
from tests.conftest import approve_charity

NOON = datetime.combine(clock.today(), time(12), tzinfo=UTC)


@pytest.fixture(autouse=True)
def frozen(monkeypatch):
    monkeypatch.setattr(clock, "now", lambda: NOON)


@pytest.fixture
def owner(owner_with_business):
    return owner_with_business()


@pytest.fixture
def make_listing(client, owner):
    product = client.post(
        "/api/v1/products",
        headers=owner,
        json={"name": "Loaf", "category": "bakery", "unit": "unit", "unit_price": "3"},
    ).json()
    batch = client.post(
        "/api/v1/inventory",
        headers=owner,
        json={
            "product_id": product["id"],
            "quantity": "20",
            "expiry_date": str(clock.today() + timedelta(days=2)),
        },
    ).json()

    def _make() -> int:
        response = client.post(
            "/api/v1/donations",
            headers=owner,
            json={
                "batch_id": batch["id"],
                "quantity": "2",
                "pickup_from": NOON.isoformat(),
                "pickup_until": (NOON + timedelta(hours=4)).isoformat(),
                "food_safety_confirmed": True,
            },
        )
        assert response.status_code == 201, response.text
        return response.json()["id"]

    return _make


def make_charity(client, register, name, per_day=5):
    headers = register(f"{name}@example.org", role="charity")
    profile = {
        "name": name,
        "address": "2 Road",
        "city": "Pune",
        "registration_number": "1234567",
        "accepted_categories": ["bakery"],
        "collect_from": "00:00",
        "collect_until": "23:59",
        "max_collections_per_day": per_day,
    }
    assert client.post("/api/v1/charities", headers=headers, json=profile).status_code == 201
    approve_charity(client, headers)
    return headers


def take(client, charity, listing_id):
    assert client.post(f"/api/v1/donations/{listing_id}/accept", headers=charity).status_code == 201


def book(client, charity, listing_id):
    body = {"scheduled_at": (NOON + timedelta(hours=1)).isoformat(), "collector_name": "Sam"}
    response = client.post(f"/api/v1/claims/{listing_id}/schedule", headers=charity, json=body)
    assert response.status_code == 200, response.text


def matches(client, owner, listing_id) -> dict:
    return client.get(f"/api/v1/donations/{listing_id}/matches", headers=owner).json()


def test_a_fully_booked_charity_is_not_offered_or_told(client, owner, register, make_listing):
    charity = make_charity(client, register, "small", per_day=1)
    first = make_listing()
    take(client, charity, first)
    book(client, charity, first)
    before = client.get("/api/v1/notifications", headers=charity).json()["unread_count"]

    second = make_listing()

    assert client.get("/api/v1/notifications", headers=charity).json()["unread_count"] == before
    offered = client.get("/api/v1/donations/available", headers=charity).json()
    assert offered["listings"] == [] and offered["not_matched"] == {"booked": 1}
    refused = client.post(f"/api/v1/donations/{second}/accept", headers=charity)
    assert refused.status_code == 422 and "daily limit" in refused.json()["detail"]
    assert matches(client, owner, second)["matches"] == []


def test_the_shop_sees_history_change_the_ranking(client, owner, register, make_listing):
    steady = make_charity(client, register, "aaa")
    flaky = make_charity(client, register, "bbb")
    for charity, gives_up in ((steady, False), (flaky, True)):
        for _ in range(3):
            listing_id = make_listing()
            take(client, charity, listing_id)
            if gives_up:
                client.post(f"/api/v1/claims/{listing_id}/withdraw", headers=charity, json={})
            else:
                book(client, charity, listing_id)
                client.post(f"/api/v1/claims/{listing_id}/confirm-collection", headers=charity)
    newcomer = make_charity(client, register, "ccc")
    assert newcomer

    ranked = matches(client, owner, make_listing())["matches"]

    points = {
        match["charity_name"]: {p["label"]: p["points"] for p in match["score_parts"]}
        for match in ranked
    }
    assert points["aaa"]["Follow-through"] > points["ccc"]["Follow-through"]
    assert points["ccc"]["Follow-through"] > points["bbb"]["Follow-through"]
    assert points["ccc"]["Sharing round"] > points["aaa"]["Sharing round"]
    assert [m["charity_name"] for m in ranked][-1] == "bbb"
