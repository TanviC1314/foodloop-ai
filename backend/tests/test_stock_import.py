from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from app.core import clock

TODAY = clock.today()
SAMPLE_DIR = Path(__file__).resolve().parents[2] / "data" / "sample"
HEADER = "product_name,quantity,received_date,expiry_date,category,unit,unit_price,storage"


def day(offset: int) -> str:
    return (TODAY + timedelta(days=offset)).isoformat()


def row(name="Bagel", quantity=12, received=-1, expires=2, details="bakery,unit,1.20,ambient"):
    return f"{name},{quantity},{day(received)},{day(expires)},{details}"


def upload(client, headers, *rows, filename="stock.csv"):
    content = "\n".join([HEADER, *rows]).encode()
    response = client.post(
        "/api/v1/inventory/imports",
        headers=headers,
        files={"file": (filename, content, "text/csv")},
    )
    assert response.status_code == 201, response.text
    return response.json()


def stock(client, headers) -> list[tuple[str, Decimal]]:
    batches = client.get("/api/v1/inventory", headers=headers).json()
    return sorted((b["product"]["name"], Decimal(b["quantity"])) for b in batches)


def products(client, headers) -> list[dict]:
    return client.get("/api/v1/products", headers=headers).json()


@pytest.fixture
def owner(owner_with_business):
    return owner_with_business()


def test_import_creates_products_batches_and_history(client, owner):
    report = upload(
        client,
        owner,
        row(),
        row(received=0, expires=3, quantity=5),
        row("Milk", "4.5", details="dairy,litre,0.90,chilled"),
    )

    assert (report["rows_total"], report["rows_imported"]) == (3, 3)
    assert report["products_created"] == ["Bagel", "Milk"]
    assert stock(client, owner) == [("Bagel", 5), ("Bagel", 12), ("Milk", Decimal("4.5"))]
    [bagel, milk] = products(client, owner)
    assert (milk["storage"], milk["unit"], milk["is_donatable"]) == ("chilled", "litre", True)
    movements = client.get("/api/v1/inventory/movements", headers=owner).json()
    assert {(m["movement_type"], m["reason"]) for m in movements} == {
        ("received", "Imported from CSV")
    }


def test_uploading_a_file_again_does_not_double_the_stock(client, owner):
    upload(client, owner, row())

    again = upload(client, owner, row(), row(received=0, expires=3, details=",,,"))

    assert (again["rows_imported"], again["rows_duplicate"]) == (1, 1)
    assert again["products_created"] == []
    assert "was not added again" in again["issues"][0]["message"]
    assert stock(client, owner) == [("Bagel", 12), ("Bagel", 12)]


def test_a_batch_that_has_been_used_up_still_counts_as_recorded(client, owner):
    upload(client, owner, row())
    [batch] = client.get("/api/v1/inventory", headers=owner).json()
    client.post(
        f"/api/v1/inventory/{batch['id']}/movements",
        headers=owner,
        json={"movement_type": "waste", "quantity": "12"},
    )

    assert upload(client, owner, row())["rows_duplicate"] == 1
    assert stock(client, owner) == []


def test_a_removed_batch_can_be_imported_again(client, owner):
    upload(client, owner, row(quantity=99))  # a mistake
    [batch] = client.get("/api/v1/inventory", headers=owner).json()
    client.delete(f"/api/v1/inventory/{batch['id']}", headers=owner)

    assert upload(client, owner, row(quantity=9))["rows_imported"] == 1
    assert stock(client, owner) == [("Bagel", 9)]


def test_existing_products_are_never_changed_by_an_import(client, owner):
    upload(client, owner, row())
    before = products(client, owner)

    report = upload(
        client,
        owner,
        row(received=0, expires=4, details="pantry,unit,9.99,ambient"),
        row(received=0, expires=5, details=",kg,,"),
    )

    assert (report["rows_imported"], report["rows_rejected"]) == (1, 1)
    assert products(client, owner) == before


def test_bad_rows_do_not_create_products_or_stock(client, owner):
    report = upload(client, owner, row(details="bakery,unit,1.20,"))

    assert (report["rows_imported"], report["rows_rejected"]) == (0, 1)
    assert products(client, owner) == []
    assert stock(client, owner) == []


def test_imported_products_work_with_the_sales_import(client, owner):
    upload(client, owner, row())

    content = f"date,product_name,quantity_sold\n{day(-1)},bagel,7".encode()
    sales = client.post(
        "/api/v1/sales/imports", headers=owner, files={"file": ("s.csv", content, "text/csv")}
    )

    assert sales.json()["rows_imported"] == 1


def test_report_can_be_read_back_and_is_private(client, owner, owner_with_business, register):
    created = upload(client, owner, row(), "x", filename="C:\\stock\\monday.csv")
    other = owner_with_business("other@example.com")
    url = f"/api/v1/inventory/imports/{created['id']}"

    assert client.get(url, headers=owner).json() == created
    [summary] = client.get("/api/v1/inventory/imports", headers=owner).json()
    assert summary["filename"] == "monday.csv"
    assert client.get(url, headers=other).status_code == 404
    assert client.get("/api/v1/inventory/imports", headers=other).json() == []
    charity = register("help@example.org", role="charity")
    assert client.get("/api/v1/inventory/imports", headers=charity).status_code == 403


def test_unreadable_file_saves_nothing(client, owner):
    response = client.post(
        "/api/v1/inventory/imports",
        headers=owner,
        files={"file": ("s.csv", b"name,qty\n1,2\n", "text/csv")},
    )

    assert response.status_code == 422
    assert "Missing column(s)" in response.json()["detail"]
    assert client.get("/api/v1/inventory/imports", headers=owner).json() == []


def upload_sample(client, headers, kind: str, name: str) -> dict:
    url = {"stock": "/api/v1/inventory/imports", "sales": "/api/v1/sales/imports"}[kind]
    files = {"file": (name, (SAMPLE_DIR / name).read_bytes(), "text/csv")}
    response = client.post(url, headers=headers, files=files)
    assert response.status_code == 201, response.text
    return response.json()


def counts(report: dict) -> tuple[int, int, int]:
    return report["rows_imported"], report["rows_duplicate"], report["rows_rejected"]


def test_sample_files_set_up_a_new_shop_as_documented(client, owner):
    clean = upload_sample(client, owner, "stock", "stock_synthetic.csv")
    assert counts(clean) == (6, 0, 0)
    assert len(clean["products_created"]) == 4

    # No product needs adding by hand before the sales files.
    assert counts(upload_sample(client, owner, "sales", "sales_synthetic.csv")) == (224, 0, 0)
    assert counts(upload_sample(client, owner, "sales", "sales_with_errors.csv")) == (2, 2, 6)
    assert counts(upload_sample(client, owner, "stock", "stock_with_errors.csv")) == (1, 2, 5)
