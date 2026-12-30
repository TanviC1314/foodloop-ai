"""Parse and validate a sales CSV. Pure functions: no database access."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.services.csv_common import (
    MAX_PRICE,
    MAX_QUANTITY,
    Issue,
    IssueKind,
    parse_date,
    parse_number,
    read_csv,
    resolve_repeats,
    shorten,
)

REQUIRED_COLUMNS = ("date", "product_name", "quantity_sold")
OPTIONAL_COLUMNS = ("unit_price", "sold_out")
_YES = {"yes", "y", "true", "1"}
_NO = {"no", "n", "false", "0", ""}


@dataclass(frozen=True)
class SaleRow:
    row: int
    product_id: int
    product_name: str
    sale_date: date
    quantity: Decimal
    unit_price: Decimal | None
    sold_out: bool = False


@dataclass(frozen=True)
class ParsedFile:
    rows_total: int
    rows: list[SaleRow]
    issues: list[Issue]
    ignored_columns: list[str]


def parse_sales_csv(content: bytes, products: Mapping[str, int], today: date) -> ParsedFile:
    """`products` maps lower-cased product names to ids."""
    file = read_csv(content, REQUIRED_COLUMNS)
    rows: list[SaleRow] = []
    issues: list[Issue] = []
    for record in file.records:
        problems: list[str] = []
        if record.values is None:
            problems.append(file.wrong_length(record))
        else:
            row = _parse_row(record.line, record.values, products, today, problems)
        if problems:
            issues.append(Issue(record.line, IssueKind.ERROR, "; ".join(problems)))
        else:
            rows.append(row)

    unique_rows, repeat_issues = resolve_repeats(
        rows,
        key=lambda r: (r.product_id, r.sale_date),
        value=lambda r: (r.quantity, r.unit_price, r.sold_out),
        describe=lambda r: f"'{shorten(r.product_name)}' on {r.sale_date}",
        # Often a till export with one row per transaction.
        advice="Combine them into one daily total.",
    )
    return ParsedFile(
        rows_total=len(file.records),
        rows=unique_rows,
        issues=sorted(issues + repeat_issues, key=lambda issue: issue.row),
        ignored_columns=file.ignored_columns(REQUIRED_COLUMNS + OPTIONAL_COLUMNS),
    )


def _parse_row(
    line: int,
    record: dict[str, str],
    products: Mapping[str, int],
    today: date,
    problems: list[str],
) -> SaleRow | None:
    sale_date = parse_date(record["date"], "date", problems)
    if sale_date and sale_date > today:
        problems.append(f"date {sale_date} is in the future")

    name = record["product_name"]
    product_id = products.get(name.lower())
    if not name:
        problems.append("product_name is missing")
    elif product_id is None:
        problems.append(
            f"Unknown product '{shorten(name)}'. Add it under Products or import stock first."
        )

    quantity = parse_number(record["quantity_sold"], "quantity_sold", 3, MAX_QUANTITY, problems)
    unit_price = None
    if record.get("unit_price"):
        unit_price = parse_number(record["unit_price"], "unit_price", 2, MAX_PRICE, problems)

    sold_out = record.get("sold_out", "").lower()
    if sold_out not in _YES | _NO:
        problems.append(f"sold_out must be yes or no, not '{shorten(sold_out)}'")

    if problems:
        return None
    return SaleRow(line, product_id, name, sale_date, quantity, unit_price, sold_out in _YES)
