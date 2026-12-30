"""Suggested collection times: the rules on their own, then through the API."""

from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.core import clock
from app.services.collection_times import Booking, suggest
from app.services.matching import Slot
from tests.conftest import approve_charity

ZONE = ZoneInfo("UTC")
NOON = datetime.combine(clock.today(), time(12), tzinfo=UTC)


def at(hour: int, minute: int = 0, day: int = 0) -> datetime:
    return NOON.replace(hour=hour, minute=minute) + timedelta(days=day)


def times(advice) -> list[datetime]:
    return [suggestion.at for suggestion in advice.suggestions]


def test_the_soonest_time_leaves_notice_and_is_a_quarter_hour():
    advice = suggest([Slot(at(12), at(13))], at(12, 2), [], 3, ZONE)

    assert times(advice) == [at(12, 45)]
    assert advice.note is None


def test_a_long_slot_also_offers_a_later_time_and_another_day():
    slots = [Slot(at(12), at(18)), Slot(at(9, day=1), at(17, day=1))]

    advice = suggest(slots, NOON, [], 3, ZONE)

    assert times(advice) == [at(12, 30), at(15, 15), at(9, day=1)]


def test_a_collection_already_booked_at_the_same_shop_comes_first():
    bookings = [Booking(at(15), same_shop=True), Booking(at(14), same_shop=False)]

    advice = suggest([Slot(at(12), at(16))], NOON, bookings, 5, ZONE)

    assert times(advice)[0] == at(15)
    assert "one trip" in advice.suggestions[0].reason
    assert at(14) not in times(advice)  # another shop: not the same trip


def test_a_full_day_is_skipped():
    slots = [Slot(at(12), at(17)), Slot(at(9, day=1), at(17, day=1))]
    bookings = [Booking(at(13), same_shop=True)]

    advice = suggest(slots, NOON, bookings, 1, ZONE)

    assert all(moment.date() == at(9, day=1).date() for moment in times(advice))


def test_when_every_day_is_full_it_says_so():
    advice = suggest([Slot(at(12), at(17))], NOON, [Booking(at(13), False)], 1, ZONE)

    assert advice.suggestions == ()
    assert "limit of 1" in advice.note


def test_too_little_time_left_suggests_nothing():
    advice = suggest([Slot(at(12), at(12, 20))], NOON, [], 3, ZONE)

    assert advice.suggestions == ()
    assert "Too little time" in advice.note


def test_a_time_near_the_end_is_flagged():
    advice = suggest([Slot(at(12), at(12, 45))], NOON, [], 3, ZONE)

    assert times(advice) == [at(12, 30)]
    assert "last moment" in advice.suggestions[0].reason


# --- through the API -------------------------------------------------------


@pytest.fixture
def frozen(monkeypatch):
    monkeypatch.setattr(clock, "now", lambda: NOON)


def _charity(client, register, email):
    headers = register(email, role="charity")
    profile = {
        "name": email,
        "address": "2 Road",
        "city": "Pune",
        "registration_number": "1234567",
        "accepted_categories": ["bakery"],
        "collect_from": "09:00",
        "collect_until": "17:00",
        "max_collections_per_day": 3,
    }
    assert client.post("/api/v1/charities", headers=headers, json=profile).status_code == 201
    approve_charity(client, headers)
    return headers


def test_every_suggestion_can_be_booked(client, owner_with_business, register, frozen):
    owner = owner_with_business()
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
            "quantity": "10",
            "expiry_date": str(clock.today() + timedelta(days=5)),
        },
    ).json()
    listing = client.post(
        "/api/v1/donations",
        headers=owner,
        json={
            "batch_id": batch["id"],
            "quantity": "3",
            "pickup_from": NOON.isoformat(),
            "pickup_until": (NOON + timedelta(days=1)).isoformat(),
            "food_safety_confirmed": True,
        },
    ).json()["id"]
    charity = _charity(client, register, "help@example.org")
    stranger = _charity(client, register, "other@example.org")
    url = f"/api/v1/claims/{listing}/suggested-times"
    assert client.get(url, headers=charity).status_code == 404  # not accepted yet
    client.post(f"/api/v1/donations/{listing}/accept", headers=charity)

    advice = client.get(url, headers=charity).json()

    assert advice["note"] is None
    assert len(advice["suggestions"]) == 3
    for suggestion in advice["suggestions"]:
        booked = client.post(
            f"/api/v1/claims/{listing}/schedule",
            headers=charity,
            json={"scheduled_at": suggestion["at"], "collector_name": "Sam"},
        )
        assert booked.status_code == 200, booked.text

    assert client.get(url, headers=stranger).status_code == 404
    assert client.get(url, headers=owner).status_code == 403
    client.post(f"/api/v1/claims/{listing}/confirm-collection", headers=charity)
    assert client.get(url, headers=charity).status_code == 409
