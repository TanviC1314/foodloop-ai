from datetime import timedelta
from decimal import Decimal

import pytest

from app.core import clock

TODAY = clock.today()


def day(offset: int) -> str:
    return (TODAY + timedelta(days=offset)).isoformat()


def add_product(client, headers, name="Croissant", **overrides) -> int:
    body = {"name": name, "category": "bakery", "unit": "unit", "unit_price": "2", **overrides}
    response = client.post("/api/v1/products", headers=headers, json=body)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def add_stock(client, headers, product_id, quantity, expires_in) -> int:
    response = client.post(
        "/api/v1/inventory",
        headers=headers,
        json={
            "product_id": product_id,
            "quantity": str(quantity),
            "received_date": day(min(expires_in, 0)),
            "expiry_date": day(expires_in),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def add_sales(client, headers, name, per_day, days=42, ending=-1):
    """`per_day` units on each of `days` days, the last one `ending` days from today."""
    rows = [f"{day(ending - i)},{name},{per_day}" for i in range(days)]
    content = "\n".join(["date,product_name,quantity_sold", *rows]).encode()
    response = client.post(
        "/api/v1/sales/imports", headers=headers, files={"file": ("s.csv", content, "text/csv")}
    )
    assert response.json()["rows_rejected"] == 0, response.text


def forecast(client, headers, **body):
    response = client.post("/api/v1/forecasts", headers=headers, json=body)
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def owner(owner_with_business):
    return owner_with_business()


def test_surplus_is_predicted_from_sales_stock_and_expiry(client, owner):
    product = add_product(client, owner)
    add_sales(client, owner, "Croissant", 10)
    batch = add_stock(client, owner, product, 25, expires_in=1)

    [result] = forecast(client, owner, horizon_days=3)["products"]

    # 10 sell today and 10 tomorrow, leaving 5 of 25.
    assert result["status"] == "ok"
    assert Decimal(result["predicted_demand"]) == 30
    assert Decimal(result["predicted_surplus"]) == 5
    assert result["mae"] == 0
    assert [d["quantity"] for d in result["daily_demand"]] == [10, 10, 10]
    [outlook] = result["batches"]
    assert (outlook["batch_id"], outlook["action"]) == (batch, "donate")
    assert "about 5 of 25." in outlook["reason"]
    assert any("ordering or making less" in note for note in result["notes"])


def test_every_models_error_is_reported_best_first_and_survives_reading_again(client, owner):
    add_product(client, owner)
    add_sales(client, owner, "Croissant", 10)

    [result] = forecast(client, owner)["products"]
    scores = result["model_scores"]

    assert [score["model"] for score in scores][0] == result["model_name"]
    assert len(scores) == 6
    assert [s["mae"] for s in scores] == sorted(s["mae"] for s in scores)
    assert scores[0]["mae"] == result["mae"]
    assert all(s["observations"] > 0 for s in scores)
    assert client.get("/api/v1/forecasts/latest", headers=owner).json()["products"] == [result]


def test_no_model_scores_are_claimed_without_enough_history(client, owner):
    add_product(client, owner)
    add_sales(client, owner, "Croissant", 10, days=5)

    [result] = forecast(client, owner)["products"]

    assert result["model_scores"] == []


def test_too_little_history_reports_unknown_surplus_rather_than_zero(client, owner):
    product = add_product(client, owner)
    add_sales(client, owner, "Croissant", 10, days=5)
    add_stock(client, owner, product, 25, expires_in=1)

    [result] = forecast(client, owner)["products"]

    assert result["status"] == "insufficient_history"
    assert result["predicted_demand"] is None
    assert result["predicted_surplus"] is None
    assert result["batches"][0]["action"] == "review"
    assert "5 recorded so far" in result["notes"][0]


def test_todays_partial_sales_are_not_used(client, owner):
    add_product(client, owner)
    add_sales(client, owner, "Croissant", 10)
    add_sales(client, owner, "Croissant", 999, days=1, ending=0)

    [result] = forecast(client, owner, horizon_days=1)["products"]

    assert Decimal(result["predicted_demand"]) == 10
    assert result["last_sale_date"] == day(-1)


def test_old_and_patchy_history_is_flagged(client, owner):
    add_product(client, owner)
    add_sales(client, owner, "Croissant", 10, days=10, ending=-40)
    add_sales(client, owner, "Croissant", 10, days=5, ending=-20)

    [result] = forecast(client, owner)["products"]

    assert any("20 days old" in note for note in result["notes"])
    assert any("Record 0" in note for note in result["notes"])


def test_urgent_products_come_first_and_idle_ones_are_left_out(client, owner):
    calm = add_product(client, owner, "Apple tart")
    urgent = add_product(client, owner, "Zebra cake")
    add_product(client, owner, "Never used")
    add_sales(client, owner, "Zebra cake", 1)
    add_stock(client, owner, calm, 5, expires_in=30)
    add_stock(client, owner, urgent, 20, expires_in=0)

    products = forecast(client, owner)["products"]

    assert [p["product_name"] for p in products] == ["Zebra cake", "Apple tart"]


def test_a_run_is_a_snapshot_and_can_be_read_again(client, owner):
    product = add_product(client, owner)
    add_sales(client, owner, "Croissant", 10)
    batch = add_stock(client, owner, product, 25, expires_in=1)
    first = forecast(client, owner)

    client.delete(f"/api/v1/inventory/{batch}", headers=owner)

    latest = client.get("/api/v1/forecasts/latest", headers=owner).json()
    assert latest == first
    assert forecast(client, owner)["products"][0]["batches"] == []
    assert client.get(f"/api/v1/forecasts/{first['id']}", headers=owner).json() == first


@pytest.mark.parametrize("horizon", [0, 15])
def test_horizon_is_limited(client, owner, horizon):
    response = client.post("/api/v1/forecasts", headers=owner, json={"horizon_days": horizon})
    assert response.status_code == 422


def test_forecasts_are_private_and_owner_only(client, owner, owner_with_business, register):
    add_product(client, owner)
    add_sales(client, owner, "Croissant", 10)
    run = forecast(client, owner)
    other = owner_with_business("other@example.com")
    charity = register("help@example.org", role="charity")

    assert client.get("/api/v1/forecasts/latest", headers=other).status_code == 404
    assert client.get(f"/api/v1/forecasts/{run['id']}", headers=other).status_code == 404
    assert forecast(client, other)["products"] == []
    assert client.get("/api/v1/forecasts/latest", headers=charity).status_code == 403
    assert client.get("/api/v1/forecasts/latest").status_code == 401
