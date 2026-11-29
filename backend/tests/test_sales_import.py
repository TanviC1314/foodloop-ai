from decimal import Decimal
from pathlib import Path

import pytest

from app.services import import_common

SAMPLE_DIR = Path(__file__).resolve().parents[2] / "data" / "sample"
HEADER = "date,product_name,quantity_sold\n"
SAMPLE_PRODUCTS = {
    "Butter croissant": "bakery",
    "Sourdough loaf": "bakery",
    "Chicken sandwich": "prepared_meals",
    "Greek yoghurt": "dairy",
}


def add_product(client, headers, name: str, category: str = "bakery") -> int:
    response = client.post(
        "/api/v1/products",
        headers=headers,
        json={"name": name, "category": category, "unit": "unit", "unit_price": "2"},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def upload(client, headers, text: str | bytes, filename: str = "sales.csv"):
    content = text.encode() if isinstance(text, str) else text
    return client.post(
        "/api/v1/sales/imports", headers=headers, files={"file": (filename, content, "text/csv")}
    )


def sales(client, headers) -> list[tuple[str, str, Decimal]]:
    rows = client.get("/api/v1/sales", headers=headers).json()
    return [(r["sale_date"], r["product_name"], Decimal(r["quantity"])) for r in rows]


@pytest.fixture
def owner(owner_with_business, client):
    headers = owner_with_business()
    add_product(client, headers, "Croissant")
    return headers


def test_good_rows_are_saved_and_bad_rows_reported(client, owner):
    response = upload(
        client,
        owner,
        HEADER + "2026-01-01,Croissant,5\n2026-01-02,Bagel,3\n2026-01-03,croissant,8\n",
    )

    assert response.status_code == 201, response.text
    report = response.json()
    assert (report["rows_total"], report["rows_imported"]) == (3, 2)
    assert (report["rows_rejected"], report["rows_duplicate"]) == (1, 0)
    assert report["issues"][0]["row"] == 3
    assert sales(client, owner) == [
        ("2026-01-03", "Croissant", 8),
        ("2026-01-01", "Croissant", 5),
    ]


def test_reimport_skips_recorded_days_and_keeps_saved_values(client, owner):
    upload(client, owner, HEADER + "2026-01-01,Croissant,5\n")

    report = upload(
        client, owner, HEADER + "2026-01-01,Croissant,99\n2026-01-02,Croissant,4\n"
    ).json()

    assert (report["rows_imported"], report["rows_duplicate"]) == (1, 1)
    assert "already recorded" in report["issues"][0]["message"]
    assert sales(client, owner) == [
        ("2026-01-02", "Croissant", 4),
        ("2026-01-01", "Croissant", 5),
    ]


def test_report_can_be_read_back_later(client, owner):
    created = upload(client, owner, HEADER + "bad,Croissant,5\n", "C:\\tills\\week1.csv").json()

    [summary] = client.get("/api/v1/sales/imports", headers=owner).json()
    assert (summary["id"], summary["filename"]) == (created["id"], "week1.csv")
    detail = client.get(f"/api/v1/sales/imports/{created['id']}", headers=owner).json()
    assert detail["issues"] == created["issues"]


def test_unreadable_file_saves_nothing(client, owner):
    response = upload(client, owner, "when,what\n1,2\n")

    assert response.status_code == 422
    assert "Missing column(s)" in response.json()["detail"]
    assert client.get("/api/v1/sales/imports", headers=owner).json() == []


def test_long_issue_lists_are_truncated_but_counted(client, owner, monkeypatch):
    monkeypatch.setattr(import_common, "MAX_STORED_ISSUES", 2)

    report = upload(client, owner, HEADER + "bad,Croissant,1\n" * 3).json()

    assert report["rows_rejected"] == 3
    assert len(report["issues"]) == 2
    assert report["issues_truncated"] is True


def test_import_does_not_change_stock(client, owner):
    product_id = client.get("/api/v1/products", headers=owner).json()[0]["id"]
    client.post(
        "/api/v1/inventory",
        headers=owner,
        json={"product_id": product_id, "quantity": "10", "expiry_date": "2099-01-01"},
    )

    upload(client, owner, HEADER + "2026-01-01,Croissant,5\n")

    [batch] = client.get("/api/v1/inventory", headers=owner).json()
    assert Decimal(batch["quantity"]) == 10


def test_unit_cannot_change_once_sales_exist(client, owner):
    [product] = client.get("/api/v1/products", headers=owner).json()
    upload(client, owner, HEADER + "2026-01-01,Croissant,5\n")
    changed = {**{k: v for k, v in product.items() if k != "id"}, "unit": "kg"}

    response = client.put(f"/api/v1/products/{product['id']}", headers=owner, json=changed)

    assert response.status_code == 409


def test_sales_are_private_to_each_business(client, owner, owner_with_business):
    report = upload(client, owner, HEADER + "2026-01-01,Croissant,5\n").json()
    other = owner_with_business("other@example.com")

    assert client.get("/api/v1/sales", headers=other).json() == []
    assert client.get("/api/v1/sales/imports", headers=other).json() == []
    url = f"/api/v1/sales/imports/{report['id']}"
    assert client.get(url, headers=other).status_code == 404
    # The other business has no "Croissant", so it cannot write into the first one's history.
    assert upload(client, other, HEADER + "2026-01-02,Croissant,5\n").json()["rows_imported"] == 0
    assert len(sales(client, owner)) == 1


def test_upload_requires_an_owner(client, register):
    charity = register("help@example.org", role="charity")
    assert upload(client, {}, HEADER).status_code == 401
    assert upload(client, charity, HEADER).status_code == 403


def test_sample_files_behave_as_documented(client, owner_with_business):
    headers = owner_with_business("sample@example.com")
    for name, category in SAMPLE_PRODUCTS.items():
        add_product(client, headers, name, category)

    clean = upload(client, headers, (SAMPLE_DIR / "sales_synthetic.csv").read_bytes()).json()
    assert clean["rows_imported"] == clean["rows_total"] == 224

    faulty = upload(client, headers, (SAMPLE_DIR / "sales_with_errors.csv").read_bytes()).json()
    counts = (faulty["rows_imported"], faulty["rows_duplicate"], faulty["rows_rejected"])
    assert counts == (2, 2, 6)
