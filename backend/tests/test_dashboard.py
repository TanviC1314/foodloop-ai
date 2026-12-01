"""Every dashboard figure, built up through the public API.

The clock is frozen at noon UTC on a real date; history entries use the same clock.
"""

from datetime import UTC, datetime, time, timedelta
from decimal import Decimal

import pytest

from app.core import clock
from tests.conftest import approve_charity

TODAY = clock.today()
NOON = datetime.combine(TODAY, time(12), tzinfo=UTC)
MONDAY = TODAY - timedelta(days=TODAY.weekday())


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch):
    now = [NOON]
    monkeypatch.setattr(clock, "now", lambda: now[0])

    def move(**delta) -> None:
        now[0] += timedelta(**delta)

    return move


@pytest.fixture
def owner(owner_with_business):
    return owner_with_business()


@pytest.fixture
def charity(client, register):
    headers = register("help@example.org", role="charity")
    profile = {
        "name": "Food Bank",
        "address": "2 Road",
        "city": "Pune",
        "registration_number": "1234567",
        "accepted_categories": ["bakery"],
        "collect_from": "00:00",
        "collect_until": "23:59",
        "max_collections_per_day": 20,
    }
    assert client.post("/api/v1/charities", headers=headers, json=profile).status_code == 201
    approve_charity(client, headers)
    return headers


def post(client, headers, path, **body):
    response = client.post(f"/api/v1/{path}", headers=headers, json=body)
    assert response.status_code < 300, response.text
    return response.json()


def product(client, owner, name, unit="unit", price="2.00") -> int:
    body = {"name": name, "category": "bakery", "unit": unit, "unit_price": price}
    return post(client, owner, "products", **body)["id"]


def batch(client, owner, product_id, quantity, expires_in) -> int:
    return post(
        client,
        owner,
        "inventory",
        product_id=product_id,
        quantity=str(quantity),
        received_date=str(TODAY + timedelta(days=min(expires_in, 0))),
        expiry_date=str(TODAY + timedelta(days=expires_in)),
    )["id"]


def sales(client, owner, name, per_day, days=28):
    rows = [f"{TODAY - timedelta(days=i)},{name},{per_day}" for i in range(1, days + 1)]
    content = "\n".join(["date,product_name,quantity_sold", *rows]).encode()
    client.post(
        "/api/v1/sales/imports", headers=owner, files={"file": ("s.csv", content, "text/csv")}
    )


def listing(client, owner, batch_id, quantity, hours=4) -> int:
    now = clock.now()
    return post(
        client,
        owner,
        "donations",
        batch_id=batch_id,
        quantity=str(quantity),
        pickup_from=now.isoformat(),
        pickup_until=(now + timedelta(hours=hours)).isoformat(),
        food_safety_confirmed=True,
    )["id"]


def collect(client, charity, listing_id):
    post(client, charity, f"donations/{listing_id}/accept")
    when = {"scheduled_at": clock.now().isoformat(), "collector_name": "Sam"}
    post(client, charity, f"claims/{listing_id}/schedule", **when)
    post(client, charity, f"claims/{listing_id}/confirm-collection")


def dashboard(client, owner) -> dict:
    response = client.get("/api/v1/dashboard", headers=owner)
    assert response.status_code == 200, response.text
    return response.json()


def totals(items) -> dict[str, Decimal]:
    return {item["unit"]: Decimal(item["quantity"]) for item in items}


def test_a_new_business_sees_zeros_and_unknowns_rather_than_invented_figures(client, owner):
    result = dashboard(client, owner)

    assert result["at_risk"] == {"expired": 0, "expiring_soon": 0, "batches": []}
    assert result["surplus"] is None
    assert result["donations"]["acceptance_rate"] is None
    assert result["donations"]["rescued"] == []
    assert [week["donations"] for week in result["weekly_collections"]] == [0] * 8
    assert result["weekly_collections"][-1]["week_start"] == str(MONDAY)


def test_stock_at_risk_lists_expired_and_expiring_batches(client, owner):
    bread = product(client, owner, "Bread")
    batch(client, owner, bread, 2, expires_in=-1)
    batch(client, owner, bread, 3, expires_in=2)
    batch(client, owner, bread, 4, expires_in=10)

    risk = dashboard(client, owner)["at_risk"]

    assert (risk["expired"], risk["expiring_soon"]) == (1, 1)
    assert [b["days_to_expiry"] for b in risk["batches"]] == [-1, 2]


def test_predicted_surplus_comes_from_the_latest_forecast(client, owner):
    bread = product(client, owner, "Bread", price="2.50")
    flour = product(client, owner, "Flour", unit="kg", price="1.00")
    new = product(client, owner, "New cake")
    for name in ("Bread", "Flour"):
        sales(client, owner, name, 1)
    batch(client, owner, bread, 11, expires_in=0)
    stock = batch(client, owner, flour, "4.5", expires_in=0)
    batch(client, owner, new, 3, expires_in=1)
    post(client, owner, "forecasts", horizon_days=3)

    surplus = dashboard(client, owner)["surplus"]

    # One of each sells today: 10 loaves at 2.50 and 3.5 kg at 1.00 are left.
    assert [(p["product_name"], Decimal(p["value"])) for p in surplus["products"]] == [
        ("Bread", Decimal("25.00")),
        ("Flour", Decimal("3.50")),
    ]
    assert Decimal(surplus["total_value"]) == Decimal("28.50")
    assert totals(surplus["totals"]) == {"unit": 10, "kg": Decimal("3.5")}
    assert surplus["unknown_products"] == 1
    assert surplus["outdated"] is False

    post(client, owner, f"inventory/{stock}/movements", movement_type="waste", quantity="1")
    assert dashboard(client, owner)["surplus"]["outdated"] is True


def test_donation_figures_follow_each_listing_to_its_outcome(client, owner, charity, frozen_clock):
    bread = batch(client, owner, product(client, owner, "Bread"), 50, expires_in=5)
    flour = batch(client, owner, product(client, owner, "Flour", unit="kg"), 20, expires_in=5)

    completed = listing(client, owner, bread, 6)
    collect(client, charity, completed)
    post(client, owner, f"donations/{completed}/complete")
    collect(client, charity, listing(client, owner, flour, "2.5"))
    post(client, charity, f"donations/{listing(client, owner, bread, 1)}/accept")  # held
    listing(client, owner, bread, 2, hours=48)  # still open
    listing(client, owner, bread, 3, hours=1)  # will expire unclaimed
    withdrawn = listing(client, owner, bread, 4)
    post(client, owner, f"donations/{withdrawn}/cancel")  # cancelled by the shop
    frozen_clock(hours=5)

    result = dashboard(client, owner)["donations"]

    assert (result["open"], result["held"], result["overdue"]) == (1, 1, 1)
    assert (result["collected"], result["completed"]) == (1, 1)
    assert totals(result["rescued"]) == {"unit": 6, "kg": Decimal("2.5")}
    # Three accepted and one ignored; the open and shop-cancelled ones are undecided.
    assert (result["accepted"], result["decided"]) == (3, 4)
    assert result["acceptance_rate"] == 0.75


def test_collections_are_counted_in_the_week_they_happened(client, owner, charity, frozen_clock):
    stock = batch(client, owner, product(client, owner, "Bread"), 50, expires_in=30)
    collect(client, charity, listing(client, owner, stock, 1))
    frozen_clock(days=7)
    collect(client, charity, listing(client, owner, stock, 1))
    collect(client, charity, listing(client, owner, stock, 1))
    # "Today" is derived from the same clock, so the last bucket is the new week.
    weeks = dashboard(client, owner)["weekly_collections"]

    assert [week["donations"] for week in weeks[-2:]] == [1, 2]
    assert sum(week["donations"] for week in weeks) == 3


def test_each_business_sees_only_its_own_figures(client, owner, charity, owner_with_business):
    stock = batch(client, owner, product(client, owner, "Bread"), 5, expires_in=0)
    collect(client, charity, listing(client, owner, stock, 1))
    other = owner_with_business("other@example.com")

    result = dashboard(client, other)

    assert result["at_risk"]["batches"] == []
    assert (result["donations"]["collected"], result["donations"]["accepted"]) == (0, 0)
    assert client.get("/api/v1/dashboard", headers=charity).status_code == 403
    assert client.get("/api/v1/dashboard").status_code == 401
