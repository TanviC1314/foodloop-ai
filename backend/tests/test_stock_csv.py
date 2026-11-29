from datetime import date
from decimal import Decimal

import pytest

from app.core.errors import BusinessRuleError
from app.models.inventory import ProductCategory, StorageRequirement, Unit
from app.services.csv_common import IssueKind
from app.services.stock_csv import ExistingProduct, parse_stock_csv

TODAY = date(2026, 3, 10)
EXISTING = {"milk": ExistingProduct(1, Unit.LITRE, StorageRequirement.CHILLED)}
HEADER = "product_name,quantity,received_date,expiry_date,category,unit,unit_price,storage\n"
NEW = "Bagel,12,2026-03-09,2026-03-11,bakery,unit,1.20,ambient"


def parse(*lines: str, header: str = HEADER):
    return parse_stock_csv((header + "\n".join(lines) + "\n").encode(), EXISTING, TODAY)


def test_rows_for_existing_and_new_products():
    result = parse("MILK,4.5,2026-03-09,2026-03-15,,,,", NEW)

    assert result.issues == []
    assert [(r.product_key, r.quantity) for r in result.rows] == [
        ("milk", Decimal("4.5")),
        ("bagel", 12),
    ]
    [bagel] = result.new_products.values()
    assert (bagel.name, bagel.category, bagel.unit, bagel.is_donatable) == (
        "Bagel",
        ProductCategory.BAKERY,
        Unit.UNIT,
        True,
    )


def test_choices_are_forgiving_about_case_and_spaces():
    result = parse("Wrap,3,2026-03-09,2026-03-10,Prepared Meals,Unit,3,CHILLED")

    assert result.new_products["wrap"].category == ProductCategory.PREPARED_MEALS


def test_new_product_details_may_be_given_on_any_of_its_rows():
    result = parse("Bagel,5,2026-03-08,2026-03-10,,,,", NEW)

    assert result.issues == []
    assert len(result.rows) == 2


def test_donatable_can_be_switched_off():
    header = HEADER.strip() + ",donatable\n"

    result = parse(f"{NEW},no", header=header)

    assert result.new_products["bagel"].is_donatable is False


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("Bagel,12,2026-03-09,2026-03-11,bakery,unit,1.20,", "must give its storage"),
        ("Bagel,12,2026-03-09,2026-03-11,,,,", "must give its category, unit"),
        ("Bagel,12,2026-03-09,2026-03-11,bread,unit,1,ambient", "category 'bread' must be one of"),
        ("Bagel,0,2026-03-09,2026-03-11,bakery,unit,1,ambient", "more than zero"),
        ("Bagel,-1,2026-03-09,2026-03-11,bakery,unit,1,ambient", "cannot be negative"),
        ("Milk,1,,2026-03-11,,,,", "received_date is missing"),
        ("Milk,1,2026-03-11,2026-03-12,,,,", "is in the future"),
        ("Milk,1,2026-03-09,2026-03-08,,,,", "before received_date"),
        ("Milk,1,09/03/2026,2026-03-12,,,,", "not a date in YYYY-MM-DD form"),
        ("Milk,1,2026-03-09,2026-03-12,,unit,,", "unit 'unit' does not match"),
        ("Milk,1,2026-03-09,2026-03-12,,,,ambient", "storage 'ambient' does not match"),
        (",1,2026-03-09,2026-03-12,,,,", "product_name is missing"),
        ("Milk,1,2026-03-09", "Expected 8 values but found 3"),
    ],
)
def test_invalid_rows_are_rejected_with_a_reason(line, message):
    result = parse(line)

    assert result.rows == []
    assert result.new_products == {}
    [issue] = result.issues
    assert (issue.row, issue.kind) == (2, IssueKind.ERROR)
    assert message in issue.message


def test_disagreeing_details_for_a_new_product_reject_all_its_rows():
    result = parse(NEW, "Bagel,3,2026-03-08,2026-03-10,bakery,unit,1.20,chilled")

    assert result.rows == []
    assert [i.row for i in result.issues] == [2, 3]
    assert "disagree about: storage" in result.issues[0].message


def test_a_product_with_no_usable_row_is_not_created():
    result = parse("Bagel,oops,2026-03-09,2026-03-11,bakery,unit,1.20,ambient")

    assert result.new_products == {}


def test_repeated_batches_follow_the_same_rule_as_sales():
    identical = parse(NEW, NEW)
    assert len(identical.rows) == 1
    assert identical.issues[0].kind == IssueKind.DUPLICATE

    different = parse(NEW, NEW.replace(",12,", ",13,"))
    assert different.rows == []
    assert "Combine them into one row" in different.issues[0].message


def test_required_columns():
    with pytest.raises(BusinessRuleError) as error:
        parse_stock_csv(b"product_name,quantity\nMilk,1\n", EXISTING, TODAY)
    assert "received_date, expiry_date" in error.value.message
