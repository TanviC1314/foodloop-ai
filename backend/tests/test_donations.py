from datetime import UTC, datetime, time, timedelta
from decimal import Decimal

import pytest

from app.core import clock
from tests.conftest import approve_charity

TODAY = clock.today()
CHARITY_PROFILE = {
    "name": "City Food Bank",
    "address": "2 Station Road",
    "city": "Pune",
    "registration_number": "1234567",
    "accepted_categories": ["bakery"],
    "collect_from": "09:00",
    "collect_until": "17:00",
    "max_collections_per_day": 3,
}
PRODUCT = {"name": "Croissant", "category": "bakery", "unit": "unit", "unit_price": "2"}


def add_product(client, headers, **overrides) -> int:
    response = client.post("/api/v1/products", headers=headers, json={**PRODUCT, **overrides})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def add_stock(client, headers, product_id, quantity=20, expires_in=2) -> int:
    response = client.post(
        "/api/v1/inventory",
        headers=headers,
        json={
            "product_id": product_id,
            "quantity": str(quantity),
            "received_date": (TODAY + timedelta(days=min(expires_in, 0))).isoformat(),
            "expiry_date": (TODAY + timedelta(days=expires_in)).isoformat(),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def offer(batch_id, quantity="8", **overrides) -> dict:
    now = clock.now()
    return {
        "batch_id": batch_id,
        "quantity": quantity,
        "pickup_from": now.isoformat(),
        "pickup_until": (now + timedelta(minutes=30)).isoformat(),
        "food_safety_confirmed": True,
        **overrides,
    }


def donate(client, headers, batch_id, **overrides):
    return client.post("/api/v1/donations", headers=headers, json=offer(batch_id, **overrides))


def stock(client, headers) -> dict[int, Decimal]:
    batches = client.get("/api/v1/inventory", headers=headers).json()
    return {b["id"]: Decimal(b["quantity"]) for b in batches}


def movements(client, headers) -> list[tuple[str, Decimal]]:
    rows = client.get("/api/v1/inventory/movements", headers=headers).json()
    return [(m["movement_type"], Decimal(m["quantity_delta"])) for m in reversed(rows)]


def pass_time(monkeypatch, **delta):
    later = clock.now() + timedelta(**delta)
    monkeypatch.setattr(clock, "now", lambda: later)


@pytest.fixture(autouse=True)
def midday(monkeypatch):
    """Keep short pickup windows inside today, whatever time the tests run."""
    noon = datetime.combine(TODAY, time(12), tzinfo=UTC)
    monkeypatch.setattr(clock, "now", lambda: noon)


@pytest.fixture
def owner(owner_with_business):
    return owner_with_business()


@pytest.fixture
def batch(client, owner) -> int:
    return add_stock(client, owner, add_product(client, owner))


@pytest.fixture
def charity(client, register):
    headers = register("help@example.org", role="charity")
    response = client.post("/api/v1/charities", headers=headers, json=CHARITY_PROFILE)
    assert response.status_code == 201, response.text
    approve_charity(client, headers)
    return headers


def test_listing_sets_the_food_aside_and_records_who_did_it(client, owner, batch):
    response = donate(client, owner, batch, notes="Contains gluten")

    assert response.status_code == 201, response.text
    listing = response.json()
    assert (listing["status"], Decimal(listing["quantity"])) == ("available", 8)
    [change] = listing["history"]
    assert (change["from_status"], change["to_status"]) == (None, "available")
    assert change["changed_by"] == "Test User"
    assert stock(client, owner) == {batch: 12}
    assert movements(client, owner)[-1] == ("donation_reserved", -8)


def test_reserved_food_cannot_be_listed_or_wasted_again(client, owner, batch):
    donate(client, owner, batch, quantity="15")

    assert donate(client, owner, batch, quantity="6").status_code == 422
    wasted = client.post(
        f"/api/v1/inventory/{batch}/movements",
        headers=owner,
        json={"movement_type": "waste", "quantity": "6"},
    )
    assert wasted.status_code == 422
    assert stock(client, owner) == {batch: 5}


def test_cancelling_returns_the_food_once(client, owner, batch):
    listing = donate(client, owner, batch, quantity="20").json()
    assert stock(client, owner) == {}
    url = f"/api/v1/donations/{listing['id']}/cancel"

    cancelled = client.post(url, headers=owner, json={"reason": "Sold after all"})

    assert cancelled.json()["status"] == "cancelled"
    last = cancelled.json()["history"][-1]
    assert (last["from_status"], last["note"]) == ("available", "Sold after all")
    assert client.post(url, headers=owner, json={}).status_code == 409
    assert stock(client, owner) == {batch: 20}


def test_an_untaken_listing_expires_and_releases_its_food(client, owner, batch, monkeypatch):
    listing = donate(client, owner, batch).json()

    pass_time(monkeypatch, minutes=31)

    # Reading stock is enough; nobody has to open the donations page.
    assert stock(client, owner) == {batch: 20}
    expired = client.get(f"/api/v1/donations/{listing['id']}", headers=owner).json()
    assert expired["status"] == "expired"
    assert expired["history"][-1]["changed_by"] is None
    assert movements(client, owner)[-1] == ("donation_released", 8)
    assert stock(client, owner) == {batch: 20}


@pytest.mark.parametrize(
    "overrides",
    [
        {"food_safety_confirmed": False},
        {"quantity": "0"},
        {"quantity": "21"},
        {"quantity": "1.5"},
        {"pickup_from": "2099-01-01T10:00:00"},  # no timezone
        {"pickup_until": "2000-01-01T00:00:00+00:00"},
    ],
)
def test_invalid_listings_are_rejected_and_reserve_nothing(client, owner, batch, overrides):
    assert donate(client, owner, batch, **overrides).status_code == 422
    assert stock(client, owner) == {batch: 20}


def test_pickup_must_end_by_the_expiry_date(client, owner, batch):
    too_late = (clock.now() + timedelta(days=3)).isoformat()

    response = donate(client, owner, batch, pickup_until=too_late)

    assert response.status_code == 422
    assert "by the expiry date" in response.json()["detail"]


def test_expired_and_non_donatable_food_is_refused(client, owner):
    old = add_stock(client, owner, add_product(client, owner), expires_in=-1)
    sushi = add_product(client, owner, name="Sushi", is_donatable=False)

    assert "Expired food" in donate(client, owner, old).json()["detail"]
    refused = donate(client, owner, add_stock(client, owner, sushi))
    assert "not donatable" in refused.json()["detail"]


def test_listed_food_is_protected_from_edits(client, owner):
    product = add_product(client, owner)
    batch = add_stock(client, owner, product)
    donate(client, owner, batch, quantity="20")
    dates = {
        "received_date": TODAY.isoformat(),
        "expiry_date": (TODAY + timedelta(days=9)).isoformat(),
    }
    url = f"/api/v1/products/{product}"

    assert client.delete(f"/api/v1/inventory/{batch}", headers=owner).status_code == 409
    assert client.put(f"/api/v1/inventory/{batch}", headers=owner, json=dates).status_code == 409
    assert client.delete(url, headers=owner).status_code == 409
    chilled = {**PRODUCT, "storage": "chilled"}
    assert client.put(url, headers=owner, json=chilled).status_code == 409
    renamed = {**PRODUCT, "unit_price": "3"}
    assert client.put(url, headers=owner, json=renamed).status_code == 200


def test_charity_sees_open_listings_without_the_street_address(client, owner, batch, charity):
    donate(client, owner, batch)

    response = client.get("/api/v1/donations/available", headers=charity)

    assert response.status_code == 200, response.text
    [listing] = response.json()["listings"]
    assert (listing["business_name"], listing["city"]) == ("Corner Bakery", "Pune")
    assert (listing["product_name"], listing["storage"]) == ("Croissant", "ambient")
    assert "address" not in listing
    assert "history" not in listing


def test_closed_listings_are_not_offered(client, owner, batch, charity, monkeypatch):
    cancelled = donate(client, owner, batch, quantity="1").json()
    client.post(f"/api/v1/donations/{cancelled['id']}/cancel", headers=owner, json={})
    donate(client, owner, batch, quantity="2")

    pass_time(monkeypatch, hours=1)

    available = client.get("/api/v1/donations/available", headers=charity).json()
    assert (available["listings"], available["not_matched_count"]) == ([], 0)


def test_listings_are_private_to_their_business_and_role(
    client, owner, batch, charity, owner_with_business, register
):
    listing = donate(client, owner, batch).json()
    other = owner_with_business("other@example.com")
    url = f"/api/v1/donations/{listing['id']}"

    assert donate(client, other, batch).status_code == 404
    assert client.get("/api/v1/donations", headers=other).json() == []
    assert client.get(url, headers=other).status_code == 404
    assert client.post(f"{url}/cancel", headers=other, json={}).status_code == 404
    assert client.get("/api/v1/donations", headers=charity).status_code == 403
    assert donate(client, charity, batch).status_code == 403
    assert client.get("/api/v1/donations/available", headers=owner).status_code == 403
    unregistered = register("new@example.org", role="charity")
    assert client.get("/api/v1/donations/available", headers=unregistered).status_code == 404


def add_charity(client, register, email, **overrides):
    headers = register(email, role="charity")
    body = {**CHARITY_PROFILE, "name": email.split("@")[0], **overrides}
    response = client.post("/api/v1/charities", headers=headers, json=body)
    assert response.status_code == 201, response.text
    approve_charity(client, headers)
    return headers


def test_shop_sees_suitable_charities_ranked_with_reasons(client, owner, batch, register):
    add_charity(client, register, "small@example.org", max_collections_per_day=1)
    add_charity(client, register, "big@example.org", max_collections_per_day=10)
    add_charity(client, register, "faraway@example.org", city="Delhi")
    add_charity(client, register, "dairyonly@example.org", accepted_categories=["dairy"])
    listing = donate(client, owner, batch).json()

    response = client.get(f"/api/v1/donations/{listing['id']}/matches", headers=owner)

    assert response.status_code == 200, response.text
    result = response.json()
    assert [m["charity_name"] for m in result["matches"]] == ["big", "small"]
    best = result["matches"][0]
    assert best["score"] == sum(part["points"] for part in best["score_parts"])
    assert "Accepts bakery food" in best["reasons"]
    assert result["not_matched_count"] == 2
    assert result["not_matched"] == {"city": 1, "category": 1}
    assert "address" not in best


def test_charity_is_only_offered_what_it_can_take(client, owner, register):
    bread = add_stock(client, owner, add_product(client, owner))
    milk_id = add_product(client, owner, name="Milk", category="dairy", storage="chilled")
    donate(client, owner, bread)
    donate(client, owner, add_stock(client, owner, milk_id))
    warm = add_charity(
        client, register, "warm@example.org", accepted_categories=["bakery", "dairy"]
    )

    result = client.get("/api/v1/donations/available", headers=warm).json()

    assert [item["product_name"] for item in result["listings"]] == ["Croissant"]
    assert result["listings"][0]["match"]["first_collection_from"].startswith(str(TODAY))
    assert (result["not_matched_count"], result["not_matched"]) == (1, {"storage": 1})

    # Matches follow the profile as it is now.
    profile = client.get("/api/v1/charities/me", headers=warm).json()
    for field in ("id", "verification_status", "verification_note"):
        profile.pop(field)
    client.put("/api/v1/charities/me", headers=warm, json={**profile, "has_refrigeration": True})
    result = client.get("/api/v1/donations/available", headers=warm).json()
    assert len(result["listings"]) == 2


def test_matches_are_for_open_listings_of_your_own_business(
    client, owner, batch, charity, owner_with_business
):
    listing = donate(client, owner, batch).json()
    url = f"/api/v1/donations/{listing['id']}/matches"

    assert client.get(url, headers=owner_with_business("other@example.com")).status_code == 404
    assert client.get(url, headers=charity).status_code == 403
    client.post(f"/api/v1/donations/{listing['id']}/cancel", headers=owner, json={})
    assert client.get(url, headers=owner).status_code == 409
