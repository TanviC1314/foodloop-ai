"""Locations through the API: saving them, matching on them and what others get to see.

The clock is frozen at noon UTC. The shop is in central Leeds.
"""

from datetime import UTC, datetime, time, timedelta

import pytest

from app.core import clock
from tests.conftest import approve_charity

TODAY = clock.today()
NOON = datetime.combine(TODAY, time(12), tzinfo=UTC)
SHOP = {"latitude": 53.8000, "longitude": -1.5500}
BUSINESS = {
    "name": "Corner Bakery",
    "business_type": "bakery",
    "address": "1 High Street",
    "city": "Pune",
}
CHARITY = {
    "name": "Food Bank",
    "address": "2 Station Road",
    "city": "Pune",
    "registration_number": "1234567",
    "accepted_categories": ["bakery"],
    "collect_from": "09:00",
    "collect_until": "23:00",
    "max_collections_per_day": 3,
}


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch):
    monkeypatch.setattr(clock, "now", lambda: NOON)


def north(km: float) -> dict:
    return {"latitude": SHOP["latitude"] + km / 111.195, "longitude": SHOP["longitude"]}


@pytest.fixture
def owner(owner_with_business):
    return owner_with_business()


def place_shop(client, owner, **location):
    response = client.put("/api/v1/businesses/me", headers=owner, json={**BUSINESS, **location})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def make_charity(client, register):
    def _make(name="help", **changes):
        headers = register(f"{name}@example.org", role="charity")
        body = {**CHARITY, "name": name, **changes}
        response = client.post("/api/v1/charities", headers=headers, json=body)
        assert response.status_code == 201, response.text
        approve_charity(client, headers)
        return headers

    return _make


@pytest.fixture
def make_listing(client, owner):
    def _make() -> int:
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
                "expiry_date": str(TODAY + timedelta(days=2)),
            },
        ).json()
        response = client.post(
            "/api/v1/donations",
            headers=owner,
            json={
                "batch_id": batch["id"],
                "quantity": "5",
                "pickup_from": NOON.isoformat(),
                "pickup_until": (NOON + timedelta(hours=8)).isoformat(),
                "food_safety_confirmed": True,
            },
        )
        assert response.status_code == 201, response.text
        return response.json()["id"]

    return _make


def available(client, charity) -> dict:
    return client.get("/api/v1/donations/available", headers=charity).json()


def matches(client, owner, listing) -> dict:
    return client.get(f"/api/v1/donations/{listing}/matches", headers=owner).json()


def told(client, headers) -> int:
    return client.get("/api/v1/notifications/unread-count", headers=headers).json()["unread_count"]


@pytest.mark.parametrize(
    "location",
    [
        {"latitude": 53.8},
        {"longitude": -1.5},
        {"latitude": 91, "longitude": 0},
        {"latitude": 0, "longitude": 181},
    ],
)
def test_a_location_must_be_complete_and_on_the_globe(client, owner, register, location):
    shop = client.put("/api/v1/businesses/me", headers=owner, json={**BUSINESS, **location})
    headers = register("help@example.org", role="charity")
    charity = client.post("/api/v1/charities", headers=headers, json={**CHARITY, **location})

    assert (shop.status_code, charity.status_code) == (422, 422)


@pytest.mark.parametrize("limit", [0, 201])
def test_the_travel_limit_is_bounded(client, register, limit):
    headers = register("help@example.org", role="charity")
    body = {**CHARITY, "max_travel_km": limit}

    assert client.post("/api/v1/charities", headers=headers, json=body).status_code == 422


def test_locations_are_saved_and_can_be_removed(client, owner, make_charity):
    assert place_shop(client, owner, **SHOP)["latitude"] == 53.8
    assert place_shop(client, owner)["latitude"] is None

    charity = make_charity()
    saved = client.get("/api/v1/charities/me", headers=charity).json()
    assert (saved["latitude"], saved["max_travel_km"]) == (None, 10)


def test_distance_decides_who_is_told_and_who_can_accept(client, owner, make_charity, make_listing):
    place_shop(client, owner, **SHOP)
    near = make_charity("near", city="Pudsey", **north(3))
    far = make_charity("far", city="Pune", **north(30))
    willing = make_charity("willing", city="York", max_travel_km=40, **north(30))
    listing = make_listing()

    assert (told(client, near), told(client, far), told(client, willing)) == (1, 0, 1)
    [offer] = available(client, near)["listings"]
    assert offer["match"]["distance_km"] == 3.0
    assert available(client, far)["not_matched"] == {"distance": 1}

    ranked = matches(client, owner, listing)
    assert [(m["charity_name"], m["distance_km"]) for m in ranked["matches"]] == [
        ("near", 3.0),
        ("willing", 30.0),
    ]
    assert ranked["not_matched"] == {"distance": 1}

    refused = client.post(f"/api/v1/donations/{listing}/accept", headers=far)
    assert refused.status_code == 422
    assert "further than you can travel" in refused.json()["detail"]
    assert client.post(f"/api/v1/donations/{listing}/accept", headers=near).status_code == 201


def test_neither_side_is_given_the_others_coordinates(client, owner, make_charity, make_listing):
    place_shop(client, owner, **SHOP)
    charity = make_charity(**north(3))
    listing = make_listing()

    seen = [str(available(client, charity)), str(matches(client, owner, listing))]
    client.post(f"/api/v1/donations/{listing}/accept", headers=charity)
    seen.append(client.get("/api/v1/claims", headers=charity).text)
    seen.append(client.get(f"/api/v1/donations/{listing}", headers=owner).text)

    for response in seen:
        assert "latitude" not in response
        assert "-1.55" not in response


def test_without_a_shop_location_the_city_still_decides(client, owner, make_charity, make_listing):
    local = make_charity("local", **north(500))
    elsewhere = make_charity("elsewhere", city="Leeds", **SHOP)
    make_listing()

    assert available(client, local)["listings"][0]["match"]["distance_km"] is None
    assert available(client, elsewhere)["not_matched"] == {"city": 1}


def test_a_location_added_later_does_not_strand_an_accepted_donation(
    client, owner, make_charity, make_listing
):
    charity = make_charity(**north(30))
    listing = make_listing()
    assert client.post(f"/api/v1/donations/{listing}/accept", headers=charity).status_code == 201
    place_shop(client, owner, **SHOP)  # now 30 km apart, beyond the limit

    booking = {"scheduled_at": (NOON + timedelta(hours=1)).isoformat(), "collector_name": "Sam"}
    booked = client.post(f"/api/v1/claims/{listing}/schedule", headers=charity, json=booking)
    assert booked.status_code == 200, booked.text
