"""Donation analytics, built up through the public API with a clock that only moves when told."""

from datetime import UTC, datetime, time, timedelta
from decimal import Decimal

import pytest

from app.core import clock
from tests.conftest import approve_charity, make_admin

NOON = datetime.combine(clock.today(), time(12), tzinfo=UTC)


@pytest.fixture(autouse=True)
def move(monkeypatch):
    now = [NOON]
    monkeypatch.setattr(clock, "now", lambda: now[0])

    def forward(**delta) -> None:
        now[0] += timedelta(**delta)

    return forward


@pytest.fixture
def owner(owner_with_business):
    return owner_with_business()


def post(client, headers, path, **body):
    response = client.post(f"/api/v1/{path}", headers=headers, json=body)
    assert response.status_code < 300, response.text
    return response.json()


def make_charity(client, register, email="help@example.org", name="Food Bank"):
    headers = register(email, role="charity")
    post(
        client,
        headers,
        "charities",
        name=name,
        address="2 Road",
        city="Pune",
        registration_number="1234567",
        accepted_categories=["bakery", "produce"],
        collect_from="00:00",
        collect_until="23:59",
        max_collections_per_day=20,
    )
    approve_charity(client, headers)
    return headers


@pytest.fixture
def charity(client, register):
    return make_charity(client, register)


def stock(client, owner, name="Bread", unit="unit", price="2.00", category="bakery") -> int:
    product = post(
        client, owner, "products", name=name, category=category, unit=unit, unit_price=price
    )
    return post(
        client,
        owner,
        "inventory",
        product_id=product["id"],
        quantity="500",
        expiry_date=str(clock.today() + timedelta(days=300)),
    )["id"]


def listing(client, owner, batch_id, quantity="1", hours=6) -> int:
    now = clock.now()
    return post(
        client,
        owner,
        "donations",
        batch_id=batch_id,
        quantity=quantity,
        pickup_from=now.isoformat(),
        pickup_until=(now + timedelta(hours=hours)).isoformat(),
        food_safety_confirmed=True,
    )["id"]


def accept(client, charity, listing_id):
    post(client, charity, f"donations/{listing_id}/accept")


def collect(client, charity, listing_id):
    when = {"scheduled_at": clock.now().isoformat(), "collector_name": "Sam"}
    post(client, charity, f"claims/{listing_id}/schedule", **when)
    post(client, charity, f"claims/{listing_id}/confirm-collection")


def analytics(client, headers, query="", path="analytics/donations") -> dict:
    response = client.get(f"/api/v1/{path}{query}", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def by_name(rows) -> dict:
    return {row["name"]: row for row in rows}


def test_with_no_listings_nothing_is_invented(client, owner):
    result = analytics(client, owner)

    assert result["listed"] == 0
    assert set(result["outcomes"].values()) == {0}
    assert result["collection_rate"] is None
    assert result["median_hours_to_accept"] is None
    assert result["median_hours_to_collect"] is None
    assert result["rescued"] == []
    assert result["by_product"] == []
    assert result["by_charity"] == []
    assert result["since"] is None
    assert [w["listed"] for w in result["by_window"]] == [0, 0, 0]


def test_every_listing_is_counted_in_exactly_one_outcome(client, owner, charity, move):
    bread = stock(client, owner)
    collected = listing(client, owner, bread, "3", hours=48)
    listing(client, owner, bread, hours=1)  # nobody takes it
    abandoned = listing(client, owner, bread, hours=2)
    cancelled = listing(client, owner, bread, hours=48)
    listing(client, owner, bread, hours=48)  # still waiting
    held = listing(client, owner, bread, hours=48)

    accept(client, charity, collected)
    collect(client, charity, collected)
    accept(client, charity, abandoned)
    post(client, charity, f"claims/{abandoned}/withdraw", reason="Van broke down")
    accept(client, charity, held)
    post(client, owner, f"donations/{cancelled}/cancel")
    move(hours=3)  # the two short windows close

    result = analytics(client, owner)

    assert result["listed"] == 6
    assert result["outcomes"] == {
        "collected": 1,
        "unclaimed": 1,
        "fell_through": 1,
        "cancelled": 1,
        "waiting": 1,
        "held": 1,
    }
    assert sum(result["outcomes"].values()) == result["listed"]
    # Cancelled, waiting and held listings have not shown whether a charity would take them.
    assert result["settled"] == 3
    assert result["collection_rate"] == pytest.approx(1 / 3)
    assert result["accepted"] == 3
    assert result["withdrawals"] == 1
    assert result["by_charity"] == [
        {"name": "Food Bank", "collected": 1, "held": 1, "withdrawn": 1}
    ]


def test_waiting_times_are_medians_in_hours(client, owner, charity, move):
    bread = stock(client, owner)
    ids = [listing(client, owner, bread, hours=100) for _ in range(3)]

    move(hours=1)
    accept(client, charity, ids[0])
    move(hours=1)
    accept(client, charity, ids[1])
    move(hours=8)
    accept(client, charity, ids[2])  # waits of 1, 2 and 10 hours
    move(hours=1)
    for listing_id in ids[:2]:
        collect(client, charity, listing_id)  # 10 and 9 hours after acceptance

    result = analytics(client, owner)

    assert result["median_hours_to_accept"] == 2
    assert result["median_hours_to_collect"] == 9.5


def test_collection_time_is_measured_from_the_acceptance_that_succeeded(
    client, owner, charity, register, move
):
    other = make_charity(client, register, "second@example.org", "Second Helpings")
    one = listing(client, owner, stock(client, owner), hours=100)

    accept(client, charity, one)
    move(hours=5)
    post(client, charity, f"claims/{one}/withdraw")
    move(hours=5)
    accept(client, other, one)
    move(hours=2)
    collect(client, other, one)

    result = analytics(client, owner)

    assert result["median_hours_to_accept"] == 0  # the first acceptance was immediate
    assert result["median_hours_to_collect"] == 2
    rows = by_name(result["by_charity"])
    assert rows["Food Bank"] == {"name": "Food Bank", "collected": 0, "held": 0, "withdrawn": 1}
    assert rows["Second Helpings"]["collected"] == 1


def test_quantities_stay_in_their_own_units_and_are_valued_at_todays_price(client, owner, charity):
    bread = stock(client, owner, price="2.00")
    apples = stock(client, owner, "Apples", unit="kg", price="3.00", category="produce")
    for batch_id, quantity in ((bread, "4"), (apples, "2.5")):
        one = listing(client, owner, batch_id, quantity)
        accept(client, charity, one)
        collect(client, charity, one)
    listing(client, owner, bread, "9")  # not collected, so not counted as rescued

    result = analytics(client, owner)

    totals = {item["unit"]: Decimal(item["quantity"]) for item in result["rescued"]}
    assert totals == {"unit": Decimal(4), "kg": Decimal("2.5")}
    assert Decimal(result["rescued_value"]) == Decimal("15.50")
    products = by_name(result["by_product"])
    assert Decimal(products["Bread"]["quantity_collected"]) == 4
    assert (products["Bread"]["listed"], products["Bread"]["collected"]) == (2, 1)
    assert products["Apples"]["unit"] == "kg"
    assert {row["name"] for row in result["by_category"]} == {"bakery", "produce"}


def test_listings_are_grouped_by_how_long_charities_had(client, owner):
    bread = stock(client, owner)
    for hours in (1, 3, 4, 24, 25):
        listing(client, owner, bread, hours=hours)

    windows = analytics(client, owner)["by_window"]

    assert [(w["name"], w["listed"]) for w in windows] == [
        ("Under 4 hours", 2),
        ("4 to 24 hours", 2),
        ("Over 24 hours", 1),
    ]


def test_a_period_covers_the_listings_made_in_it(client, owner, move):
    bread = stock(client, owner)
    listing(client, owner, bread)
    move(days=40)
    listing(client, owner, bread)

    assert analytics(client, owner, "?days=30")["listed"] == 1
    assert analytics(client, owner, "?days=90")["listed"] == 2
    assert analytics(client, owner)["listed"] == 2
    # A period of one day is today alone.
    today = analytics(client, owner, "?days=1")
    assert (today["listed"], today["since"]) == (1, today["as_of"])


def test_a_period_starts_at_midnight_on_its_first_day(client, owner, move):
    bread = stock(client, owner)
    move(hours=11, minutes=59)  # 23:59 on the first day
    listing(client, owner, bread, hours=100)
    move(days=29)

    assert analytics(client, owner, "?days=30")["listed"] == 1
    assert analytics(client, owner, "?days=29")["listed"] == 0


@pytest.mark.parametrize("query", ["?days=0", "?days=-1", "?days=4000", "?days=week"])
def test_the_period_is_validated(client, owner, query):
    assert client.get(f"/api/v1/analytics/donations{query}", headers=owner).status_code == 422


def test_a_shop_sees_only_its_own_listings(client, owner, owner_with_business, charity):
    listing(client, owner, stock(client, owner))
    other = owner_with_business("other@example.com")

    assert analytics(client, other)["listed"] == 0
    assert client.get("/api/v1/analytics/donations", headers=charity).status_code == 403
    assert client.get("/api/v1/analytics/donations").status_code == 401


def test_the_administrator_sees_the_whole_platform_by_city(
    client, owner, owner_with_business, charity
):
    listing(client, owner, stock(client, owner))
    listing(client, owner, stock(client, owner, "Buns"))
    other = owner_with_business("other@example.com")
    listing(client, other, stock(client, other))
    admin = make_admin(client, "admin@example.com")

    result = analytics(client, admin, path="admin/analytics/donations")

    assert result["listed"] == 3
    assert sum(city["listed"] for city in result["by_city"]) == 3
    assert result["by_product"] is None
    assert client.get("/api/v1/admin/analytics/donations", headers=owner).status_code == 403
    assert client.get("/api/v1/admin/analytics/donations", headers=charity).status_code == 403
    assert client.get("/api/v1/admin/analytics/donations").status_code == 401
