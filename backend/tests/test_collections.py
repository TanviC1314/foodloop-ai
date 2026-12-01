"""The donation lifecycle after listing, through the API.

The clock is frozen at noon UTC. Listings run until 16:00 and charities collect 09:00-17:00.
"""

from datetime import UTC, datetime, time, timedelta
from decimal import Decimal

import pytest

from app.core import clock
from tests.conftest import approve_charity

TODAY = clock.today()
NOON = datetime.combine(TODAY, time(12), tzinfo=UTC)
PROFILE = {
    "address": "2 Station Road",
    "city": "Pune",
    "registration_number": "1234567",
    "accepted_categories": ["bakery"],
    "collect_from": "09:00",
    "collect_until": "17:00",
    "max_collections_per_day": 3,
}


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch):
    now = [NOON]
    monkeypatch.setattr(clock, "now", lambda: now[0])

    def move_to(hour: int, minute: int = 0) -> None:
        now[0] = NOON.replace(hour=hour, minute=minute)

    return move_to


def at(hour: int, minute: int = 0) -> str:
    return NOON.replace(hour=hour, minute=minute).isoformat()


@pytest.fixture
def owner(owner_with_business):
    return owner_with_business()


@pytest.fixture
def stock(client, owner):
    product = client.post(
        "/api/v1/products",
        headers=owner,
        json={"name": "Loaf", "category": "bakery", "unit": "unit", "unit_price": "3"},
    ).json()
    return client.post(
        "/api/v1/inventory",
        headers=owner,
        json={
            "product_id": product["id"],
            "quantity": "20",
            "expiry_date": str(TODAY + timedelta(days=2)),
        },
    ).json()["id"]


@pytest.fixture
def make_listing(client, owner, stock):
    def _make(quantity="5", pickup_from=None, pickup_until=None) -> int:
        response = client.post(
            "/api/v1/donations",
            headers=owner,
            json={
                "batch_id": stock,
                "quantity": quantity,
                "pickup_from": pickup_from or at(12),
                "pickup_until": pickup_until or at(16),
                "food_safety_confirmed": True,
            },
        )
        assert response.status_code == 201, response.text
        return response.json()["id"]

    return _make


@pytest.fixture
def listing(make_listing) -> int:
    return make_listing()


@pytest.fixture
def make_charity(client, register):
    def _make(email="help@example.org", **overrides):
        headers = register(email, role="charity")
        body = {**PROFILE, "name": email.split("@")[0], **overrides}
        response = client.post("/api/v1/charities", headers=headers, json=body)
        assert response.status_code == 201, response.text
        approve_charity(client, headers)
        return headers

    return _make


@pytest.fixture
def charity(make_charity):
    return make_charity()


def post(client, headers, path, **body):
    return client.post(f"/api/v1/{path}", headers=headers, json=body)


def accept(client, headers, listing):
    return post(client, headers, f"donations/{listing}/accept")


def schedule(client, headers, listing, when=None, collector="Sam"):
    path = f"claims/{listing}/schedule"
    return post(client, headers, path, scheduled_at=when or at(13), collector_name=collector)


def donor_view(client, owner, listing) -> dict:
    return client.get(f"/api/v1/donations/{listing}", headers=owner).json()


def stock_level(client, owner) -> Decimal:
    batches = client.get("/api/v1/inventory", headers=owner).json()
    return sum((Decimal(b["quantity"]) for b in batches), Decimal(0))


def test_full_lifecycle_records_every_step_and_who_did_it(client, owner, charity, listing):
    accepted = accept(client, charity, listing)
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["status"] == "accepted"
    assert accepted.json()["address"] == "1 High Street"
    assert accepted.json()["first_collection_from"].startswith(at(12)[:16])

    assert schedule(client, charity, listing).json()["status"] == "collection_scheduled"
    held = donor_view(client, owner, listing)["collection"]
    assert (held["charity_name"], held["collector_name"]) == ("help", "Sam")

    collected = post(client, charity, f"claims/{listing}/confirm-collection")
    assert collected.json()["status"] == "collected"
    completed = post(client, owner, f"donations/{listing}/complete")

    assert completed.json()["status"] == "completed"
    assert [(h["to_status"], h["changed_by"]) for h in completed.json()["history"]] == [
        ("available", "Test User"),
        ("accepted", "help"),
        ("collection_scheduled", "help"),
        ("collected", "help"),
        ("completed", "Test User"),
    ]
    assert stock_level(client, owner) == 15  # the donated food does not come back


def test_the_business_can_confirm_collection_instead(client, owner, charity, listing):
    accept(client, charity, listing)
    schedule(client, charity, listing)

    response = post(client, owner, f"donations/{listing}/mark-collected")

    assert response.json()["status"] == "collected"
    assert response.json()["history"][-1]["changed_by"] == "Test User"


def test_a_held_listing_cannot_be_accepted_again(client, make_charity, charity, listing):
    other = make_charity("other@example.org")
    accept(client, charity, listing)

    response = accept(client, other, listing)

    assert response.status_code == 409
    assert client.get("/api/v1/donations/available", headers=other).json()["listings"] == []


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"city": "Delhi"}, "another city"),
        ({"accepted_categories": ["dairy"]}, "do not accept"),
        ({"collect_from": "18:00", "collect_until": "20:00"}, "collection hours"),
    ],
)
def test_only_a_suitable_charity_can_accept(client, make_charity, listing, overrides, reason):
    response = accept(client, make_charity(**overrides), listing)

    assert response.status_code == 422
    assert reason in response.json()["detail"]


@pytest.mark.parametrize(
    ("when", "message"),
    [
        (at(11), "in the past"),
        (at(16, 30), "inside the pickup window"),
    ],
)
def test_collection_must_be_inside_the_window(client, charity, listing, when, message):
    accept(client, charity, listing)

    response = schedule(client, charity, listing, when=when)

    assert response.status_code == 422
    assert message in response.json()["detail"]


def test_collection_must_be_within_the_charitys_hours(client, make_charity, listing):
    morning = make_charity(collect_until="13:00")
    accept(client, morning, listing)

    assert "your collection hours" in schedule(client, morning, listing, at(14)).json()["detail"]
    assert schedule(client, morning, listing, at(13)).status_code == 200


def test_daily_capacity_is_enforced_but_rescheduling_is_not_counted_twice(
    client, make_charity, make_listing
):
    small = make_charity(max_collections_per_day=1)
    first, second = make_listing(), make_listing()
    accept(client, small, first)
    accept(client, small, second)
    assert schedule(client, small, first).status_code == 200

    full = schedule(client, small, second)
    assert full.status_code == 409
    assert "daily limit" in full.json()["detail"]
    assert schedule(client, small, first, at(14)).status_code == 200

    # Giving the first one up frees the place.
    post(client, small, f"claims/{first}/withdraw")
    assert schedule(client, small, second).status_code == 200


def test_profile_changes_are_rechecked_when_scheduling(client, charity, listing):
    accept(client, charity, listing)
    changed = {**PROFILE, "name": "help", "accepted_categories": ["dairy"]}
    client.put("/api/v1/charities/me", headers=charity, json=changed)

    assert "do not accept" in schedule(client, charity, listing).json()["detail"]


def test_withdrawing_offers_the_food_again_and_hides_the_address(
    client, owner, make_charity, charity, listing
):
    accept(client, charity, listing)
    withdrawn = post(client, charity, f"claims/{listing}/withdraw", reason="Van broke down")

    body = withdrawn.json()
    assert (body["request_status"], body["status"], body["address"]) == ("withdrawn", None, None)
    view = donor_view(client, owner, listing)
    assert (view["status"], view["collection"]) == ("available", None)
    assert view["history"][-1]["note"] == "Withdrawn: Van broke down"
    assert stock_level(client, owner) == 15  # still set aside for donation
    assert accept(client, make_charity("other@example.org"), listing).status_code == 201
    # The first charity learns nothing about who holds it now.
    [mine] = client.get("/api/v1/claims", headers=charity).json()
    assert (mine["status"], mine["address"]) == (None, None)
    assert schedule(client, charity, listing).status_code == 404


def test_withdrawing_after_the_window_returns_the_food(
    client, owner, charity, listing, frozen_clock
):
    accept(client, charity, listing)
    frozen_clock(17)

    post(client, charity, f"claims/{listing}/withdraw")

    assert donor_view(client, owner, listing)["status"] == "expired"
    assert stock_level(client, owner) == 20


def test_an_accepted_donation_is_flagged_overdue_rather_than_expired(
    client, owner, charity, listing, frozen_clock
):
    accept(client, charity, listing)
    frozen_clock(17)

    view = donor_view(client, owner, listing)

    assert (view["status"], view["overdue"]) == ("accepted", True)
    assert stock_level(client, owner) == 15
    [mine] = client.get("/api/v1/claims", headers=charity).json()
    assert mine["overdue"] is True
    # A person decides: here the business takes the food back.
    cancelled = post(client, owner, f"donations/{listing}/cancel", reason="Nobody came")
    assert cancelled.json()["status"] == "cancelled"
    assert stock_level(client, owner) == 20


def test_cancelling_an_accepted_donation_needs_a_reason_and_tells_the_charity(
    client, owner, charity, listing
):
    accept(client, charity, listing)
    schedule(client, charity, listing)

    assert post(client, owner, f"donations/{listing}/cancel").status_code == 422
    post(client, owner, f"donations/{listing}/cancel", reason="Fridge failed")

    [mine] = client.get("/api/v1/claims", headers=charity).json()
    assert (mine["request_status"], mine["closing_note"]) == ("cancelled", "Fridge failed")
    assert mine["address"] is None
    assert stock_level(client, owner) == 20


def test_steps_cannot_be_skipped_or_repeated(client, owner, charity, listing):
    confirm = f"claims/{listing}/confirm-collection"
    complete = f"donations/{listing}/complete"

    assert post(client, charity, confirm).status_code == 404  # not accepted
    assert post(client, owner, complete).status_code == 409
    assert post(client, owner, f"donations/{listing}/mark-collected").status_code == 409

    accept(client, charity, listing)
    assert post(client, charity, confirm).status_code == 409  # not scheduled
    assert post(client, owner, complete).status_code == 409

    schedule(client, charity, listing)
    post(client, charity, confirm)
    assert post(client, charity, confirm).status_code == 409
    assert schedule(client, charity, listing).status_code == 409
    assert post(client, charity, f"claims/{listing}/withdraw").status_code == 409
    assert post(client, owner, f"donations/{listing}/cancel", reason="x").status_code == 409


def test_collection_cannot_be_confirmed_before_the_window_opens(client, make_listing, charity):
    later = make_listing(pickup_from=at(15), pickup_until=at(16))
    accept(client, charity, later)
    schedule(client, charity, later, at(15))

    response = post(client, charity, f"claims/{later}/confirm-collection")

    assert response.status_code == 422
    assert "not started" in response.json()["detail"]


def test_other_accounts_cannot_act_on_a_claim(
    client, owner, charity, make_charity, listing, owner_with_business
):
    accept(client, charity, listing)
    stranger = make_charity("other@example.org")
    rival = owner_with_business("rival@example.com")

    assert client.get("/api/v1/claims", headers=stranger).json() == []
    assert schedule(client, stranger, listing).status_code == 404
    assert post(client, stranger, f"claims/{listing}/withdraw").status_code == 404
    assert post(client, rival, f"donations/{listing}/mark-collected").status_code == 404
    assert post(client, rival, f"donations/{listing}/complete").status_code == 404
    assert accept(client, owner, listing).status_code == 403
    assert client.get("/api/v1/claims", headers=owner).status_code == 403
    assert post(client, charity, f"donations/{listing}/complete").status_code == 403
    assert accept(client, charity, 999).status_code == 404
