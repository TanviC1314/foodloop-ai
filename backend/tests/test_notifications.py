"""Who is told what, through the API.

The clock is frozen at noon UTC. Collections run 09:00-23:00 and listings end at 20:00.
"""

from datetime import UTC, datetime, time, timedelta

import pytest

from app.core import clock
from tests.conftest import approve_charity

TODAY = clock.today()
NOON = datetime.combine(TODAY, time(12), tzinfo=UTC)


@pytest.fixture(autouse=True)
def move_to(monkeypatch):
    now = [NOON]
    monkeypatch.setattr(clock, "now", lambda: now[0])

    def _move(hour: int, minute: int = 0) -> None:
        now[0] = NOON.replace(hour=hour, minute=minute)

    return _move


def at(hour: int, minute: int = 0) -> str:
    return NOON.replace(hour=hour, minute=minute).isoformat()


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
            "expiry_date": str(TODAY + timedelta(days=2)),
        },
    ).json()

    def _make(quantity="5") -> int:
        response = client.post(
            "/api/v1/donations",
            headers=owner,
            json={
                "batch_id": batch["id"],
                "quantity": quantity,
                "pickup_from": at(12),
                "pickup_until": at(20),
                "food_safety_confirmed": True,
            },
        )
        assert response.status_code == 201, response.text
        return response.json()["id"]

    return _make


@pytest.fixture
def make_charity(client, register):
    def _make(name="help", **overrides):
        headers = register(f"{name}@example.org", role="charity")
        body = {
            "name": name,
            "address": "2 Station Road",
            "city": "Pune",
            "registration_number": "1234567",
            "accepted_categories": ["bakery"],
            "collect_from": "09:00",
            "collect_until": "23:00",
            "max_collections_per_day": 3,
            **overrides,
        }
        response = client.post("/api/v1/charities", headers=headers, json=body)
        assert response.status_code == 201, response.text
        approve_charity(client, headers)
        return headers

    return _make


@pytest.fixture
def charity(make_charity):
    return make_charity()


def inbox(client, headers) -> list[dict]:
    response = client.get("/api/v1/notifications", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["notifications"]


def kinds(client, headers) -> list[str]:
    """Oldest first, so a test reads as a story."""
    return [n["type"] for n in reversed(inbox(client, headers))]


def unread(client, headers) -> int:
    return client.get("/api/v1/notifications/unread-count", headers=headers).json()["unread_count"]


def post(client, headers, path, **body):
    response = client.post(f"/api/v1/{path}", headers=headers, json=body)
    assert response.status_code < 300, response.text
    return response


def accept(client, charity, listing):
    post(client, charity, f"donations/{listing}/accept")


def schedule(client, charity, listing, when: str, collector="Sam"):
    path = f"claims/{listing}/schedule"
    post(client, charity, path, scheduled_at=when, collector_name=collector)


def test_a_new_listing_reaches_only_charities_that_can_take_it(
    client, owner, make_charity, make_listing
):
    suitable = make_charity("suitable")
    elsewhere = make_charity("elsewhere", city="Leeds")
    other_food = make_charity("other-food", accepted_categories=["dairy"])
    closed = make_charity("closed", collect_from="01:00", collect_until="02:00")
    closed_window = make_listing()

    [message] = inbox(client, suitable)
    assert message["type"] == "new_match"
    assert message["title"] == "New donation for you"
    assert message["body"] == (
        f"5 units of Loaf from Corner Bakery, Pune. Pickup ends {NOON:%d %b} at 20:00."
    )
    assert (message["listing_id"], message["read"]) == (closed_window, False)
    assert message["still_available"] is True
    for headers in (elsewhere, other_food, closed, owner):
        assert inbox(client, headers) == []


def test_a_deactivated_charity_is_not_told(client, engine, charity, make_listing):
    with engine.begin() as connection:
        connection.exec_driver_sql("UPDATE users SET is_active = false WHERE role = 'charity'")
    make_listing()
    with engine.connect() as connection:
        sent = connection.exec_driver_sql("SELECT COUNT(*) FROM notifications").scalar()
    assert sent == 0


def test_the_shop_hears_of_acceptance_and_scheduling_changes(client, owner, charity, make_listing):
    listing = make_listing("1")
    accept(client, charity, listing)
    schedule(client, charity, listing, at(18))
    schedule(client, charity, listing, at(19), collector="Alex")

    newest, first_booking, accepted = inbox(client, owner)
    assert accepted["title"] == "Donation accepted"
    assert accepted["body"].startswith("help accepted 1 unit of Loaf.")
    assert first_booking["title"] == "Collection scheduled"
    assert newest["title"] == "Collection time changed"
    assert "19:00. Collector: Alex." in newest["body"]
    assert accepted["still_available"] is None
    # The charity did these things itself, so it hears nothing more than the first message.
    assert kinds(client, charity) == ["new_match"]
    assert inbox(client, charity)[0]["still_available"] is False


def test_a_cancellation_tells_the_charity_holding_it_why(client, owner, charity, make_listing):
    listing = make_listing()
    accept(client, charity, listing)
    post(client, owner, f"donations/{listing}/cancel", reason="Freezer failed")

    latest = inbox(client, charity)[0]
    assert latest["type"] == "donation_cancelled"
    assert latest["body"] == (
        "Corner Bakery cancelled 5 units of Loaf, so please do not collect it. "
        "Reason: Freezer failed."
    )


def test_cancelling_an_unclaimed_listing_sends_nothing_new(client, owner, charity, make_listing):
    listing = make_listing()
    post(client, owner, f"donations/{listing}/cancel")

    [only] = inbox(client, charity)
    assert (only["type"], only["still_available"]) == ("new_match", False)


def test_withdrawing_tells_the_shop_and_offers_it_to_the_others(
    client, owner, make_charity, make_listing
):
    first, second = make_charity("first"), make_charity("second")
    listing = make_listing()
    accept(client, first, listing)
    post(client, first, f"claims/{listing}/withdraw", reason="Van broke down")

    latest = inbox(client, owner)[0]
    assert latest["type"] == "claim_withdrawn"
    assert latest["body"] == (
        "first will not collect 5 units of Loaf. It is available again. Reason: Van broke down."
    )
    assert [n["title"] for n in inbox(client, second)] == [
        "A donation is available again",
        "New donation for you",
    ]
    assert kinds(client, first) == ["new_match"]


def test_withdrawing_after_the_window_says_so_and_offers_nothing(
    client, owner, make_charity, make_listing, move_to
):
    first, second = make_charity("first"), make_charity("second")
    listing = make_listing()
    accept(client, first, listing)
    move_to(21)
    post(client, first, f"claims/{listing}/withdraw")

    assert "The pickup window has ended." in inbox(client, owner)[0]["body"]
    assert kinds(client, second) == ["new_match"]


def test_both_sides_are_reminded_once_when_a_collection_is_near(
    client, owner, charity, make_listing, move_to
):
    listing = make_listing()
    accept(client, charity, listing)
    schedule(client, charity, listing, at(18))
    move_to(15, 59)
    assert "collection_reminder" not in kinds(client, charity)

    move_to(16)  # two hours before
    assert kinds(client, charity).count("collection_reminder") == 1
    assert kinds(client, owner).count("collection_reminder") == 1
    move_to(19)
    assert kinds(client, charity).count("collection_reminder") == 1

    mine = inbox(client, charity)[0]["body"]
    assert mine == (
        f"Collect 5 units of Loaf from Corner Bakery, 1 High Street, on {NOON:%d %b} at 18:00."
    )
    assert "help is due to collect" in inbox(client, owner)[0]["body"]


def test_a_time_booked_at_short_notice_needs_no_reminder(
    client, owner, charity, make_listing, move_to
):
    listing = make_listing()
    accept(client, charity, listing)
    schedule(client, charity, listing, at(13))
    move_to(13)

    assert "collection_reminder" not in kinds(client, charity)
    assert "collection_reminder" not in kinds(client, owner)


def test_moving_the_time_later_earns_a_new_reminder(client, charity, make_listing, move_to):
    listing = make_listing()
    accept(client, charity, listing)
    schedule(client, charity, listing, at(15))
    move_to(13)
    assert kinds(client, charity).count("collection_reminder") == 1

    schedule(client, charity, listing, at(19))
    move_to(17)
    assert kinds(client, charity).count("collection_reminder") == 2


@pytest.mark.parametrize("ending", ["cancel", "withdraw", "collect"])
def test_a_collection_that_is_over_is_not_reminded(
    client, owner, charity, make_listing, move_to, ending
):
    listing = make_listing()
    accept(client, charity, listing)
    schedule(client, charity, listing, at(18))
    if ending == "cancel":
        post(client, owner, f"donations/{listing}/cancel", reason="Sold")
    elif ending == "withdraw":
        post(client, charity, f"claims/{listing}/withdraw")
    else:
        post(client, charity, f"claims/{listing}/confirm-collection")
    move_to(17)

    assert "collection_reminder" not in kinds(client, charity)
    assert "collection_reminder" not in kinds(client, owner)


def test_reading_one_or_all_updates_the_unread_count(client, charity, make_listing):
    for _ in range(3):
        make_listing("1")
    newest, middle, oldest = inbox(client, charity)
    assert unread(client, charity) == 3

    post(client, charity, f"notifications/{middle['id']}/read")
    post(client, charity, f"notifications/{middle['id']}/read")  # twice is harmless
    assert unread(client, charity) == 2

    # A later arrival, not yet seen, stays unread.
    make_listing("1")
    post(client, charity, "notifications/read-all", up_to_id=newest["id"])
    assert unread(client, charity) == 1
    assert [n["read"] for n in inbox(client, charity)] == [False, True, True, True]


def test_the_list_can_be_limited_but_counts_everything_unread(client, charity, make_listing):
    for _ in range(3):
        make_listing("1")
    response = client.get("/api/v1/notifications?limit=2", headers=charity).json()

    assert len(response["notifications"]) == 2
    assert response["unread_count"] == 3


def test_notifications_are_private(client, owner, charity, make_listing):
    make_listing()
    [theirs] = inbox(client, charity)

    response = client.post(f"/api/v1/notifications/{theirs['id']}/read", headers=owner)
    assert response.status_code == 404
    post(client, owner, "notifications/read-all", up_to_id=theirs["id"])
    assert unread(client, charity) == 1
    assert client.get("/api/v1/notifications").status_code == 401


def test_the_longest_names_and_reason_still_fit(client, owner, register):
    """PostgreSQL enforces column lengths, which SQLite does not."""
    headers = register("long@example.org", role="charity")
    long_name = "x" * 120
    profile = {
        "name": long_name,
        "address": "a" * 255,
        "city": "Pune",
        "registration_number": "1234567",
        "accepted_categories": ["bakery"],
        "collect_from": "00:00",
        "collect_until": "23:59",
        "max_collections_per_day": 3,
    }
    assert client.post("/api/v1/charities", headers=headers, json=profile).status_code == 201
    approve_charity(client, headers)
    product = client.post(
        "/api/v1/products",
        headers=owner,
        json={"name": "p" * 120, "category": "bakery", "unit": "kg", "unit_price": "3"},
    ).json()
    batch = client.post(
        "/api/v1/inventory",
        headers=owner,
        json={"product_id": product["id"], "quantity": "9", "expiry_date": str(TODAY)},
    ).json()
    listing = post(
        client,
        owner,
        "donations",
        batch_id=batch["id"],
        quantity="2.5",
        pickup_from=at(12),
        pickup_until=at(20),
        food_safety_confirmed=True,
    ).json()["id"]
    accept(client, headers, listing)
    schedule(client, headers, listing, at(13), collector="c" * 120)
    post(client, owner, f"donations/{listing}/cancel", reason="r" * 255)

    assert inbox(client, headers)[0]["body"].endswith("r" * 255 + ".")
    assert "2.5 kg of " in inbox(client, owner)[0]["body"]
