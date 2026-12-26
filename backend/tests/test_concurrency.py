"""Row locking only exists on a real database, so these tests need PostgreSQL."""

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from datetime import time as clock_time
from decimal import Decimal

import pytest

from app.core import clock
from app.services import (
    audit_service,
    donation_service,
    inventory_service,
    notification_service,
    verification_service,
)
from tests.conftest import TEST_DATABASE_URL, approve_charity, make_admin

pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL.startswith("postgresql"), reason="needs PostgreSQL row locks"
)


def test_simultaneous_waste_cannot_take_more_than_the_batch_holds(client, owner_with_business):
    headers = owner_with_business()
    product = client.post(
        "/api/v1/products",
        headers=headers,
        json={"name": "Loaf", "category": "bakery", "unit": "unit", "unit_price": "3"},
    ).json()
    batch = client.post(
        "/api/v1/inventory",
        headers=headers,
        json={
            "product_id": product["id"],
            "quantity": "10",
            "expiry_date": clock.today().isoformat(),
        },
    ).json()

    def waste_three(_: int) -> int:
        return client.post(
            f"/api/v1/inventory/{batch['id']}/movements",
            headers=headers,
            json={"movement_type": "waste", "quantity": "3"},
        ).status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(waste_three, range(8)))

    assert sorted(statuses) == [200] * 3 + [422] * 5
    [remaining] = client.get("/api/v1/inventory", headers=headers).json()
    assert Decimal(remaining["quantity"]) == 1


def test_simultaneous_imports_of_one_file_save_each_day_once(client, owner_with_business):
    headers = owner_with_business()
    client.post(
        "/api/v1/products",
        headers=headers,
        json={"name": "Loaf", "category": "bakery", "unit": "unit", "unit_price": "3"},
    )
    days = [f"2026-01-{day:02d},Loaf,4" for day in range(1, 31)]
    content = "\n".join(["date,product_name,quantity_sold", *days]).encode()

    def upload(_: int) -> tuple[int, int]:
        response = client.post(
            "/api/v1/sales/imports",
            headers=headers,
            files={"file": ("sales.csv", content, "text/csv")},
        )
        return response.status_code, response.json().get("rows_imported")

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(upload, range(4)))

    assert sorted(results) == [(201, 0)] * 3 + [(201, 30)]


@pytest.fixture
def slow_stock_changes(monkeypatch):
    """Hold each transaction open for a moment, so that simultaneous requests really overlap.

    Without this, requests often finish one after another and the test passes with no locks.
    """
    original = inventory_service.apply_movement

    def slow(*args, **kwargs):
        time.sleep(0.2)
        return original(*args, **kwargs)

    monkeypatch.setattr(inventory_service, "apply_movement", slow)


def _donatable_batch(client, headers, quantity: int) -> dict:
    product = client.post(
        "/api/v1/products",
        headers=headers,
        json={"name": "Loaf", "category": "bakery", "unit": "unit", "unit_price": "3"},
    ).json()
    tomorrow = clock.today() + timedelta(days=1)
    return client.post(
        "/api/v1/inventory",
        headers=headers,
        json={"product_id": product["id"], "quantity": str(quantity), "expiry_date": str(tomorrow)},
    ).json()


def _offer(batch_id: int, quantity: int, minutes: int = 10) -> dict:
    now = clock.now()
    return {
        "batch_id": batch_id,
        "quantity": str(quantity),
        "pickup_from": now.isoformat(),
        "pickup_until": (now + timedelta(minutes=minutes)).isoformat(),
        "food_safety_confirmed": True,
    }


def test_simultaneous_listings_cannot_promise_the_same_food(
    client, owner_with_business, slow_stock_changes
):
    headers = owner_with_business()
    batch = _donatable_batch(client, headers, 10)

    def list_all(_: int) -> int:
        offer = _offer(batch["id"], 10)
        return client.post("/api/v1/donations", headers=headers, json=offer).status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = list(pool.map(list_all, range(4)))

    assert sorted(statuses) == [201] + [422] * 3
    assert len(client.get("/api/v1/donations", headers=headers).json()) == 1


def test_simultaneous_cancellations_return_the_food_once(
    client, owner_with_business, slow_stock_changes
):
    headers = owner_with_business()
    batch = _donatable_batch(client, headers, 10)
    listing = client.post("/api/v1/donations", headers=headers, json=_offer(batch["id"], 6)).json()

    def cancel(_: int) -> int:
        url = f"/api/v1/donations/{listing['id']}/cancel"
        return client.post(url, headers=headers, json={}).status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = list(pool.map(cancel, range(4)))

    assert sorted(statuses) == [200] + [409] * 3
    [remaining] = client.get("/api/v1/inventory", headers=headers).json()
    assert Decimal(remaining["quantity"]) == 10


@pytest.fixture
def slow_status_changes(monkeypatch):
    original = donation_service.record_status

    def slow(*args, **kwargs):
        time.sleep(0.2)
        return original(*args, **kwargs)

    monkeypatch.setattr(donation_service, "record_status", slow)


def _charity(client, register, email: str, **overrides) -> dict:
    headers = register(email, role="charity")
    profile = {
        "name": email,
        "address": "2 Road",
        "city": "Pune",
        "registration_number": "1234567",
        "accepted_categories": ["bakery"],
        "collect_from": "00:00",
        "collect_until": "23:59",
        "max_collections_per_day": 5,
        **overrides,
    }
    assert client.post("/api/v1/charities", headers=headers, json=profile).status_code == 201
    approve_charity(client, headers)
    return headers


@pytest.fixture
def midday(monkeypatch):
    noon = datetime.combine(clock.today(), clock_time(12), tzinfo=UTC)
    monkeypatch.setattr(clock, "now", lambda: noon)
    return noon


def test_only_one_charity_can_accept_a_donation(
    client, owner_with_business, register, midday, slow_status_changes
):
    owner = owner_with_business()
    batch = _donatable_batch(client, owner, 10)
    listing = client.post(
        "/api/v1/donations", headers=owner, json=_offer(batch["id"], 5, minutes=60)
    ).json()
    charities = [_charity(client, register, f"c{i}@example.org") for i in range(4)]

    def accept(headers: dict) -> int:
        url = f"/api/v1/donations/{listing['id']}/accept"
        return client.post(url, headers=headers).status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = list(pool.map(accept, charities))

    assert sorted(statuses) == [201] + [409] * 3


def test_simultaneous_bookings_cannot_exceed_daily_capacity(
    client, owner_with_business, register, midday, slow_status_changes
):
    owner = owner_with_business()
    batch = _donatable_batch(client, owner, 10)
    charity = _charity(client, register, "small@example.org", max_collections_per_day=1)
    listings = []
    for _ in range(3):
        offer = _offer(batch["id"], 2, minutes=60)
        listing = client.post("/api/v1/donations", headers=owner, json=offer).json()["id"]
        accepted = client.post(f"/api/v1/donations/{listing}/accept", headers=charity)
        assert accepted.status_code == 201, accepted.text
        listings.append(listing)

    def book(listing: int) -> int:
        body = {"scheduled_at": midday.isoformat(), "collector_name": "Sam"}
        return client.post(
            f"/api/v1/claims/{listing}/schedule", headers=charity, json=body
        ).status_code

    with ThreadPoolExecutor(max_workers=3) as pool:
        statuses = list(pool.map(book, listings))

    assert sorted(statuses) == [200, 409, 409]


def test_simultaneous_stock_imports_add_each_batch_once(
    client, owner_with_business, slow_stock_changes
):
    headers = owner_with_business()
    # The product exists already, so no unique constraint can stand in for the lock.
    client.post(
        "/api/v1/products",
        headers=headers,
        json={"name": "Loaf", "category": "bakery", "unit": "unit", "unit_price": "3"},
    )
    today = clock.today()
    header = "product_name,quantity,received_date,expiry_date,category,unit,unit_price,storage"
    rows = [
        f"Loaf,4,{today - timedelta(days=i)},{today + timedelta(days=2)},bakery,unit,3,ambient"
        for i in range(5)
    ]
    content = "\n".join([header, *rows]).encode()

    def upload(_: int) -> tuple[int, int]:
        response = client.post(
            "/api/v1/inventory/imports",
            headers=headers,
            files={"file": ("stock.csv", content, "text/csv")},
        )
        return response.status_code, response.json().get("rows_imported")

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(upload, range(4)))

    assert sorted(results) == [(201, 0)] * 3 + [(201, 5)]
    assert len(client.get("/api/v1/inventory", headers=headers).json()) == 5


@pytest.fixture
def slow_notifications(monkeypatch):
    original = notification_service._add

    def slow(*args, **kwargs):
        time.sleep(0.2)
        return original(*args, **kwargs)

    monkeypatch.setattr(notification_service, "_add", slow)


def test_simultaneous_reads_send_each_reminder_once(
    client, owner_with_business, register, midday, monkeypatch, slow_notifications
):
    owner = owner_with_business()
    batch = _donatable_batch(client, owner, 10)
    charity = _charity(client, register, "help@example.org")
    offer = _offer(batch["id"], 5, minutes=300)
    listing = client.post("/api/v1/donations", headers=owner, json=offer).json()["id"]
    client.post(f"/api/v1/donations/{listing}/accept", headers=charity)
    booking = {
        "scheduled_at": (midday + timedelta(hours=3)).isoformat(),
        "collector_name": "Sam",
    }
    booked = client.post(f"/api/v1/claims/{listing}/schedule", headers=charity, json=booking)
    assert booked.status_code == 200, booked.text
    monkeypatch.setattr(clock, "now", lambda: midday + timedelta(hours=2))

    def read(_: int) -> int:
        return client.get("/api/v1/notifications", headers=charity).status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = list(pool.map(read, range(4)))

    assert statuses == [200] * 4
    notifications = client.get("/api/v1/notifications", headers=charity).json()["notifications"]
    assert [n["type"] for n in notifications].count("collection_reminder") == 1


def test_two_administrators_cannot_both_decide_on_one_charity(client, register, admin, monkeypatch):
    headers = register("help@example.org", role="charity")
    profile = {
        "name": "Food Bank",
        "registration_number": "1234567",
        "address": "2 Road",
        "city": "Pune",
        "accepted_categories": ["bakery"],
        "collect_from": "00:00",
        "collect_until": "23:59",
        "max_collections_per_day": 5,
    }
    charity_id = client.post("/api/v1/charities", headers=headers, json=profile).json()["id"]
    others = [make_admin(client, f"admin{i}@example.com") for i in range(3)]
    original = verification_service._decide

    def slow(*args, **kwargs):
        time.sleep(0.2)
        return original(*args, **kwargs)

    monkeypatch.setattr(verification_service, "_decide", slow)

    def verify(admin_headers: dict) -> int:
        url = f"/api/v1/admin/charities/{charity_id}/verify"
        return client.post(url, headers=admin_headers).status_code

    with ThreadPoolExecutor(max_workers=3) as pool:
        statuses = list(pool.map(verify, others))

    assert sorted(statuses) == [200, 409, 409]
    log = client.get("/api/v1/admin/audit-log", headers=admin).json()
    assert [entry["action"] for entry in log] == ["charity_verified"]


def _suspend(client, admin_headers, email: str) -> int:
    page = client.get(f"/api/v1/admin/users?q={email}", headers=admin_headers).json()
    url = f"/api/v1/admin/users/{page['items'][0]['id']}/suspend"
    return client.post(url, headers=admin_headers, json={"reason": "Complaints"}).status_code


def _slow(monkeypatch, module, name: str, seconds: float = 0.5) -> None:
    original = getattr(module, name)

    def slow(*args, **kwargs):
        time.sleep(seconds)
        return original(*args, **kwargs)

    monkeypatch.setattr(module, name, slow)


def test_a_listing_made_during_a_suspension_does_not_survive_it(
    client, owner_with_business, admin, monkeypatch
):
    owner = owner_with_business()
    batch = _donatable_batch(client, owner, 10)
    _slow(monkeypatch, inventory_service, "apply_movement")

    with ThreadPoolExecutor(max_workers=2) as pool:
        made = pool.submit(
            client.post, "/api/v1/donations", headers=owner, json=_offer(batch["id"], 3)
        )
        time.sleep(0.2)  # the listing is being written
        suspended = pool.submit(_suspend, client, admin, "owner@example.com")

    assert made.result().status_code == 201
    assert suspended.result() == 200
    [record] = client.get("/api/v1/admin/donations", headers=admin).json()["items"]
    assert record["status"] == "cancelled"


def test_a_claim_made_during_a_suspension_does_not_survive_it(
    client, owner_with_business, register, admin, midday, monkeypatch
):
    owner = owner_with_business()
    batch = _donatable_batch(client, owner, 10)
    listing = client.post(
        "/api/v1/donations", headers=owner, json=_offer(batch["id"], 3, minutes=60)
    ).json()
    charity = _charity(client, register, "help@example.org")
    _slow(monkeypatch, notification_service, "accepted")

    with ThreadPoolExecutor(max_workers=2) as pool:
        url = f"/api/v1/donations/{listing['id']}/accept"
        claimed = pool.submit(client.post, url, headers=charity)
        time.sleep(0.2)
        suspended = pool.submit(_suspend, client, admin, "help@example.org")

    assert claimed.result().status_code == 201, claimed.result().text
    assert suspended.result() == 200
    [record] = client.get("/api/v1/admin/donations", headers=admin).json()["items"]
    assert (record["status"], record["charity_name"]) == ("available", None)


def test_two_administrators_cannot_suspend_each_other(client, monkeypatch):
    first = make_admin(client, "first@example.com")
    second = make_admin(client, "second@example.com")
    _slow(monkeypatch, audit_service, "record")

    with ThreadPoolExecutor(max_workers=2) as pool:
        one = pool.submit(_suspend, client, first, "second@example.com")
        two = pool.submit(_suspend, client, second, "first@example.com")

    assert sorted([one.result(), two.result()]) == [200, 401]


def test_a_report_is_decided_once(
    client, owner_with_business, register, admin, midday, monkeypatch
):
    owner = owner_with_business()
    batch = _donatable_batch(client, owner, 10)
    listing = client.post(
        "/api/v1/donations", headers=owner, json=_offer(batch["id"], 3, minutes=60)
    ).json()
    charity = _charity(client, register, "help@example.org")
    report = client.post(
        f"/api/v1/donations/{listing['id']}/report",
        headers=charity,
        json={"reason": "other", "details": "Wrong"},
    ).json()
    _slow(monkeypatch, audit_service, "record")

    def decide(action: str) -> int:
        url = f"/api/v1/admin/reports/{report['id']}/{action}"
        return client.post(url, headers=admin, json={"reason": "Looked at it"}).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(decide, ["uphold", "dismiss"]))

    assert sorted(statuses) == [200, 409]
