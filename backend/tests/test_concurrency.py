"""Row locking only exists on a real database, so these tests need PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest

from app.core import clock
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
