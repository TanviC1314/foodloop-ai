"""Parse and validate a stock CSV. Pure functions: no database access.

Each row is a batch of stock to add. A product that does not exist yet can be created, but
only if the file states its category, unit, price and storage: none of those is guessed,
because storage and category decide who may safely receive the food.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

from app.models.inventory import ProductCategory, StorageRequirement, Unit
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

REQUIRED_COLUMNS = ("product_name", "quantity", "received_date", "expiry_date")
PRODUCT_COLUMNS = ("category", "unit", "unit_price", "storage")
OPTIONAL_COLUMNS = (*PRODUCT_COLUMNS, "donatable")
MAX_NAME_LENGTH = 120
_YES_NO = {"yes": True, "true": True, "no": False, "false": False}


@dataclass(frozen=True)
class ExistingProduct:
    id: int
    unit: Unit
    storage: StorageRequirement


@dataclass(frozen=True)
class NewProduct:
    name: str
    category: ProductCategory
    unit: Unit
    unit_price: Decimal
    storage: StorageRequirement
    is_donatable: bool


@dataclass(frozen=True)
class StockRow:
    row: int
    product_key: str  # the product name in lower case
    product_name: str
    quantity: Decimal
    received_date: date
    expiry_date: date


@dataclass(frozen=True)
class ParsedStockFile:
    rows_total: int
    rows: list[StockRow]
    new_products: dict[str, NewProduct]  # by product_key
    issues: list[Issue]
    ignored_columns: list[str]


def parse_stock_csv(
    content: bytes, products: Mapping[str, ExistingProduct], today: date
) -> ParsedStockFile:
    """`products` is keyed by lower-cased product name."""
    file = read_csv(content, REQUIRED_COLUMNS)
    rows: list[StockRow] = []
    issues: list[Issue] = []
    # What the file says about each product it would have to create.
    details: dict[str, dict[str, set]] = {}
    names: dict[str, str] = {}

    for record in file.records:
        if record.values is None:
            issues.append(Issue(record.line, IssueKind.ERROR, file.wrong_length(record)))
            continue
        problems: list[str] = []
        values = record.values
        stated = _parse_details(values, problems)
        name = values["product_name"]
        key = name.lower()
        existing = products.get(key)

        if not name:
            problems.append("product_name is missing")
        elif len(name) > MAX_NAME_LENGTH:
            problems.append(f"product_name is longer than {MAX_NAME_LENGTH} characters")
        elif existing:
            _check_matches(existing, stated, name, problems)
        else:
            names.setdefault(key, name)
            collected = details.setdefault(key, {})
            for column, value in stated.items():
                collected.setdefault(column, set()).add(value)

        quantity = parse_number(values["quantity"], "quantity", 3, MAX_QUANTITY, problems)
        if quantity == 0:
            problems.append("quantity must be more than zero")
        received = parse_date(values["received_date"], "received_date", problems)
        expiry = parse_date(values["expiry_date"], "expiry_date", problems)
        if received and received > today:
            problems.append(f"received_date {received} is in the future")
        if received and expiry and expiry < received:
            problems.append("expiry_date is before received_date")

        if problems:
            issues.append(Issue(record.line, IssueKind.ERROR, "; ".join(problems)))
        else:
            rows.append(StockRow(record.line, key, name, quantity, received, expiry))

    new_products, unusable = _define_products(names, details)
    for row in rows:
        if row.product_key in unusable:
            issues.append(Issue(row.row, IssueKind.ERROR, unusable[row.product_key]))
    rows = [row for row in rows if row.product_key not in unusable]

    unique_rows, repeat_issues = resolve_repeats(
        rows,
        key=lambda r: (r.product_key, r.received_date, r.expiry_date),
        value=lambda r: r.quantity,
        describe=lambda r: (
            f"'{shorten(r.product_name)}' received {r.received_date}, expiring {r.expiry_date}"
        ),
        advice="Combine them into one row.",
    )
    used = {row.product_key for row in unique_rows}
    return ParsedStockFile(
        rows_total=len(file.records),
        rows=sorted(unique_rows, key=lambda row: row.row),
        new_products={key: value for key, value in new_products.items() if key in used},
        issues=sorted(issues + repeat_issues, key=lambda issue: issue.row),
        ignored_columns=file.ignored_columns(REQUIRED_COLUMNS + OPTIONAL_COLUMNS),
    )


def _parse_details(values: dict[str, str], problems: list[str]) -> dict[str, object]:
    """The product columns that are filled in, checked."""
    stated: dict[str, object] = {}
    for column, choices in (
        ("category", ProductCategory),
        ("unit", Unit),
        ("storage", StorageRequirement),
    ):
        text = values.get(column, "")
        if text:
            choice = _choice(choices, text)
            if choice is None:
                allowed = ", ".join(member.value for member in choices)
                problems.append(f"{column} '{shorten(text)}' must be one of: {allowed}")
            else:
                stated[column] = choice
    if values.get("unit_price"):
        before = len(problems)
        price = parse_number(values["unit_price"], "unit_price", 2, MAX_PRICE, problems)
        if len(problems) == before:
            stated["unit_price"] = price
    text = values.get("donatable", "")
    if text:
        if text.lower() in _YES_NO:
            stated["donatable"] = _YES_NO[text.lower()]
        else:
            problems.append("donatable must be yes or no")
    return stated


def _choice(choices: type[StrEnum], text: str) -> StrEnum | None:
    """Accept "Prepared meals" as well as "prepared_meals"."""
    wanted = "_".join(text.lower().split())
    return next((member for member in choices if member.value == wanted), None)


def _check_matches(
    existing: ExistingProduct, stated: dict[str, object], name: str, problems: list[str]
) -> None:
    # A different unit would corrupt quantities; a different storage is a safety conflict.
    for column in ("unit", "storage"):
        recorded = getattr(existing, column)
        if column in stated and stated[column] != recorded:
            problems.append(
                f"{column} '{stated[column]}' does not match '{shorten(name)}', "
                f"which is recorded as '{recorded}'"
            )


def _define_products(
    names: dict[str, str], details: dict[str, dict[str, set]]
) -> tuple[dict[str, NewProduct], dict[str, str]]:
    """Return products that can be created, and why the others cannot."""
    products: dict[str, NewProduct] = {}
    unusable: dict[str, str] = {}
    for key, name in names.items():
        collected = details[key]
        conflicting = sorted(column for column, values in collected.items() if len(values) > 1)
        missing = [column for column in PRODUCT_COLUMNS if column not in collected]
        if conflicting:
            unusable[key] = (
                f"Rows for new product '{shorten(name)}' disagree about: {', '.join(conflicting)}"
            )
        elif missing:
            unusable[key] = (
                f"'{shorten(name)}' is a new product, so the file must give its "
                f"{', '.join(missing)}"
            )
        else:
            single = {column: next(iter(values)) for column, values in collected.items()}
            products[key] = NewProduct(
                name=name,
                category=single["category"],
                unit=single["unit"],
                unit_price=single["unit_price"],
                storage=single["storage"],
                is_donatable=single.get("donatable", True),
            )
    return products, unusable
