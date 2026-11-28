"""Row locking only exists on a real database, so these tests need PostgreSQL."""

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal

import pytest

from app.core import clock
from app.services import inventory_service
from tests.conftest import TEST_DATABASE_URL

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


def _offer(batch_id: int, quantity: int) -> dict:
    now = clock.now()
    return {
        "batch_id": batch_id,
        "quantity": str(quantity),
        "pickup_from": now.isoformat(),
        "pickup_until": (now + timedelta(minutes=10)).isoformat(),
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
