from datetime import date
from decimal import Decimal

import pytest

from app.core.errors import BusinessRuleError
from app.services import csv_common
from app.services.csv_common import IssueKind
from app.services.sales_csv import parse_sales_csv

TODAY = date(2026, 3, 10)
PRODUCTS = {"croissant": 1, "sourdough loaf": 2}
HEADER = "date,product_name,quantity_sold,unit_price\n"


def parse(text: str):
    return parse_sales_csv(text.encode(), PRODUCTS, TODAY)


def test_valid_rows_are_parsed():
    result = parse(HEADER + "2026-03-01,Croissant,12,2.50\n2026-03-01,SOURDOUGH LOAF,4.5,\n")

    assert result.issues == []
    assert result.rows_total == 2
    first, second = result.rows
    assert (first.product_id, first.sale_date, first.quantity, first.unit_price) == (
        1,
        date(2026, 3, 1),
        Decimal("12"),
        Decimal("2.50"),
    )
    assert (second.product_id, second.unit_price) == (2, None)


def test_excel_style_file_with_bom_crlf_blank_lines_and_extra_columns():
    text = "﻿Date , Product_Name,Quantity_Sold,till\r\n\r\n2026-03-01, Croissant ,3,A\r\n,,,\r\n"

    result = parse(text)

    assert [row.quantity for row in result.rows] == [3]
    assert result.rows[0].row == 3
    assert result.rows_total == 1
    assert result.ignored_columns == ["till"]


@pytest.mark.parametrize(
    ("line", "message"),
    [
        (",Croissant,1,", "date is missing"),
        ("01/03/2026,Croissant,1,", "date '01/03/2026' is not a date in YYYY-MM-DD form"),
        ("20260301,Croissant,1,", "not a date in YYYY-MM-DD form"),
        ("2026-02-30,Croissant,1,", "not a date in YYYY-MM-DD form"),
        ("2026-03-11,Croissant,1,", "is in the future"),
        ("1999-03-01,Croissant,1,", "is before 2000"),
        ("2026-03-01,,1,", "product_name is missing"),
        ("2026-03-01,Bagel,1,", "Unknown product 'Bagel'"),
        ("2026-03-01,Croissant,,", "quantity_sold is missing"),
        ("2026-03-01,Croissant,many,", "is not a number"),
        ("2026-03-01,Croissant,NaN,", "is not a number"),
        ("2026-03-01,Croissant,Infinity,", "is not a number"),
        ("2026-03-01,Croissant,-1,", "cannot be negative"),
        ("2026-03-01,Croissant,1e999999,", "is too large"),
        ("2026-03-01,Croissant,1.2345,", "at most 3 decimal places"),
        ("2026-03-01,Croissant,1,2.999", "at most 2 decimal places"),
        ("2026-03-01,Croissant,1", "Expected 4 values but found 3"),
    ],
)
def test_invalid_row_is_reported_with_its_line_number(line, message):
    result = parse(f"{HEADER}2026-03-02,Croissant,5,\n{line}\n")

    assert [row.row for row in result.rows] == [2]
    [issue] = result.issues
    assert (issue.row, issue.kind) == (3, IssueKind.ERROR)
    assert message in issue.message


def test_every_problem_in_a_row_is_reported_together():
    [issue] = parse(HEADER + "nope,Bagel,-1,\n").issues
    assert issue.message.count(";") == 2


def test_zero_sales_is_valid_information():
    assert [row.quantity for row in parse(HEADER + "2026-03-01,Croissant,0,\n").rows] == [0]


def test_identical_repeated_rows_keep_one():
    result = parse(HEADER + "2026-03-01,Croissant,5,\n2026-03-01,croissant,5.000,\n")

    assert len(result.rows) == 1
    [issue] = result.issues
    assert (issue.row, issue.kind, issue.message) == (3, IssueKind.DUPLICATE, "Same as row 2")


def test_conflicting_repeated_rows_are_all_rejected():
    result = parse(HEADER + "2026-03-01,Croissant,5,\n2026-03-01,Croissant,7,\n")

    assert result.rows == []
    assert [(i.row, i.kind) for i in result.issues] == [(2, "error"), (3, "error")]
    assert "Rows 2, 3 give different values" in result.issues[0].message


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"", "The file is empty"),
        (b"date,product_name\n", "Missing column(s): quantity_sold"),
        (b"date;product_name;quantity_sold\n", "separated by commas"),
        (b"date,date,product_name,quantity_sold\n", "more than once: date"),
        (HEADER.encode(), "no data rows"),
        (HEADER.encode("utf-16"), "not UTF-8"),
        (HEADER.encode() + b"2026-03-01,Caf\xe9,1,\n", "not UTF-8"),
        (HEADER.encode() + b'2026-03-01,"Croissant,1,\n', "not a valid CSV"),
    ],
)
def test_unreadable_file_is_refused(content, message):
    with pytest.raises(BusinessRuleError) as error:
        parse_sales_csv(content, PRODUCTS, TODAY)
    assert message in error.value.message


def test_size_and_row_limits(monkeypatch):
    with pytest.raises(BusinessRuleError, match="larger than 2 MB"):
        parse_sales_csv(b"x" * (csv_common.MAX_BYTES + 1), PRODUCTS, TODAY)

    monkeypatch.setattr(csv_common, "MAX_ROWS", 2)
    with pytest.raises(BusinessRuleError, match="more than 2 rows"):
        parse(HEADER + "2026-03-01,Croissant,1,\n" * 3)
