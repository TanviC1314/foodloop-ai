from datetime import timedelta
from decimal import Decimal

import pytest

from app.core import clock

TODAY = clock.today()
CROISSANT = {
    "name": "Croissant",
    "category": "bakery",
    "unit": "unit",
    "unit_price": "2.50",
}


def in_days(days: int) -> str:
    return (TODAY + timedelta(days=days)).isoformat()


@pytest.fixture
def owner(owner_with_business):
    return owner_with_business()


@pytest.fixture
def product_id(client, owner) -> int:
    response = client.post("/api/v1/products", headers=owner, json=CROISSANT)
    assert response.status_code == 201, response.text
    return response.json()["id"]


@pytest.fixture
def batch_id(client, owner, product_id) -> int:
    response = client.post(
        "/api/v1/inventory",
        headers=owner,
        json={"product_id": product_id, "quantity": "20", "expiry_date": in_days(2)},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def move(client, owner, batch_id, **body):
    return client.post(f"/api/v1/inventory/{batch_id}/movements", headers=owner, json=body)


def history(client, owner) -> list[tuple[str, Decimal, Decimal]]:
    movements = client.get("/api/v1/inventory/movements", headers=owner).json()
    return [
        (m["movement_type"], Decimal(m["quantity_delta"]), Decimal(m["quantity_after"]))
        for m in reversed(movements)
    ]


def test_new_batch_is_listed_with_expiry_risk_and_recorded(client, owner, batch_id):
    [batch] = client.get("/api/v1/inventory", headers=owner).json()

    assert batch["product"]["name"] == "Croissant"
    assert batch["days_to_expiry"] == 2
    assert batch["expiry_status"] == "expiring_soon"
    assert history(client, owner) == [("received", 20, 20)]


def test_waste_and_adjustment_change_stock_and_leave_history(client, owner, batch_id):
    wasted = move(client, owner, batch_id, movement_type="waste", quantity="5")
    adjusted = move(
        client, owner, batch_id, movement_type="adjustment", quantity="2", reason="Recount"
    )

    assert Decimal(wasted.json()["quantity"]) == 15
    assert Decimal(adjusted.json()["quantity"]) == 17
    assert history(client, owner) == [
        ("received", 20, 20),
        ("waste", -5, 15),
        ("adjustment", 2, 17),
    ]


def test_stock_cannot_go_negative_and_nothing_is_recorded(client, owner, batch_id):
    response = move(client, owner, batch_id, movement_type="waste", quantity="21")

    assert response.status_code == 422
    assert response.json()["detail"] == "Only 20 left in this batch"
    assert history(client, owner) == [("received", 20, 20)]


@pytest.mark.parametrize(
    "body",
    [
        {"movement_type": "waste", "quantity": "-1"},
        {"movement_type": "adjustment", "quantity": "0", "reason": "x"},
        {"movement_type": "adjustment", "quantity": "1"},
        {"movement_type": "received", "quantity": "1"},
    ],
)
def test_invalid_movements_are_rejected(client, owner, batch_id, body):
    assert move(client, owner, batch_id, **body).status_code == 422


@pytest.mark.parametrize(
    "overrides",
    [
        {"quantity": "0"},
        {"quantity": "1.2345"},
        {"expiry_date": in_days(-1)},
        {"received_date": in_days(1), "expiry_date": in_days(5)},
    ],
)
def test_invalid_batches_are_rejected(client, owner, product_id, overrides):
    body = {"product_id": product_id, "quantity": "1", "expiry_date": in_days(3), **overrides}
    assert client.post("/api/v1/inventory", headers=owner, json=body).status_code == 422


def test_batch_dates_can_be_edited_but_not_quantity(client, owner, batch_id):
    dates = {"received_date": TODAY.isoformat(), "expiry_date": in_days(10)}

    updated = client.put(f"/api/v1/inventory/{batch_id}", headers=owner, json=dates)
    assert updated.json()["expiry_status"] == "fresh"

    sneaky = client.put(
        f"/api/v1/inventory/{batch_id}", headers=owner, json={**dates, "quantity": "999"}
    )
    assert sneaky.status_code == 422


def test_removing_a_batch_keeps_its_history(client, owner, batch_id):
    assert client.delete(f"/api/v1/inventory/{batch_id}", headers=owner).status_code == 204

    assert client.get("/api/v1/inventory", headers=owner).json() == []
    assert history(client, owner) == [("received", 20, 20), ("removal", -20, 0)]
    assert move(client, owner, batch_id, movement_type="waste", quantity="1").status_code == 404


def test_product_names_are_unique_ignoring_case(client, owner, product_id):
    response = client.post(
        "/api/v1/products", headers=owner, json={**CROISSANT, "name": "croissant"}
    )
    assert response.status_code == 409


def test_product_with_stock_cannot_be_deleted_or_change_unit(client, owner, product_id, batch_id):
    url = f"/api/v1/products/{product_id}"
    assert client.delete(url, headers=owner).status_code == 409
    assert client.put(url, headers=owner, json={**CROISSANT, "unit": "kg"}).status_code == 409

    client.delete(f"/api/v1/inventory/{batch_id}", headers=owner)

    assert client.delete(url, headers=owner).status_code == 204
    assert client.get("/api/v1/products", headers=owner).json() == []
    # The name is free again once the old product is archived.
    assert client.post("/api/v1/products", headers=owner, json=CROISSANT).status_code == 201


def test_another_business_cannot_see_or_change_stock(
    client, owner_with_business, product_id, batch_id
):
    intruder = owner_with_business("other@example.com")

    assert client.get("/api/v1/products", headers=intruder).json() == []
    assert client.get("/api/v1/inventory", headers=intruder).json() == []
    assert client.get("/api/v1/inventory/movements", headers=intruder).json() == []
    assert client.delete(f"/api/v1/inventory/{batch_id}", headers=intruder).status_code == 404
    assert client.delete(f"/api/v1/products/{product_id}", headers=intruder).status_code == 404
    assert move(client, intruder, batch_id, movement_type="waste", quantity="1").status_code == 404
    stock = {"product_id": product_id, "quantity": "1", "expiry_date": in_days(1)}
    assert client.post("/api/v1/inventory", headers=intruder, json=stock).status_code == 404


def test_inventory_requires_an_owner(client, register):
    charity = register("help@example.org", role="charity")
    assert client.get("/api/v1/inventory").status_code == 401
    assert client.get("/api/v1/inventory", headers=charity).status_code == 403
