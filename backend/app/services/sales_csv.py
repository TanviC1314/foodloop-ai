"""Parse and validate a sales CSV. Pure functions: no database access.

A file that cannot be read at all raises `BusinessRuleError`. Problems with individual
rows are collected, so one bad row does not block the good ones.
"""

import csv
import io
import re
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from enum import StrEnum

from app.core.errors import BusinessRuleError

REQUIRED_COLUMNS = ("date", "product_name", "quantity_sold")
OPTIONAL_COLUMNS = ("unit_price",)
MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 20_000

EARLIEST_DATE = date(2000, 1, 1)
MAX_QUANTITY = Decimal("999999999.999")
MAX_PRICE = Decimal("99999999.99")
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


class IssueKind(StrEnum):
    ERROR = "error"
    DUPLICATE = "duplicate"


@dataclass(frozen=True)
class Issue:
    row: int
    kind: IssueKind
    message: str


@dataclass(frozen=True)
class SaleRow:
    row: int
    product_id: int
    product_name: str
    sale_date: date
    quantity: Decimal
    unit_price: Decimal | None


@dataclass(frozen=True)
class ParsedFile:
    rows_total: int
    rows: list[SaleRow]
    issues: list[Issue]
    ignored_columns: list[str]


def parse_sales_csv(content: bytes, products: Mapping[str, int], today: date) -> ParsedFile:
    """`products` maps lower-cased product names to ids. Row numbers are file line numbers."""
    reader = csv.reader(io.StringIO(_decode(content), newline=""), strict=True)
    try:
        header = _read_header(reader)
        records = []
        for values in reader:
            if not any(value.strip() for value in values):
                continue
            records.append((reader.line_num, values))
            if len(records) > MAX_ROWS:
                raise BusinessRuleError(f"The file has more than {MAX_ROWS:,} rows. Split it up.")
    except csv.Error as error:
        raise BusinessRuleError(
            f"The file is not a valid CSV (line {reader.line_num}: {error})"
        ) from error

    if not records:
        raise BusinessRuleError("The file has a header but no data rows")

    rows: list[SaleRow] = []
    issues: list[Issue] = []
    for line, values in records:
        problems: list[str] = []
        row = _parse_row(line, header, values, products, today, problems)
        if row is None:
            issues.append(Issue(line, IssueKind.ERROR, "; ".join(problems)))
        else:
            rows.append(row)

    unique_rows, repeat_issues = _resolve_repeats(rows)
    known = set(REQUIRED_COLUMNS) | set(OPTIONAL_COLUMNS)
    return ParsedFile(
        rows_total=len(records),
        rows=unique_rows,
        issues=sorted(issues + repeat_issues, key=lambda issue: issue.row),
        ignored_columns=[name for name in header if name and name not in known],
    )


def _decode(content: bytes) -> str:
    if len(content) > MAX_BYTES:
        raise BusinessRuleError("The file is larger than 2 MB. Split it up.")
    if b"\x00" not in content:
        try:
            return content.decode("utf-8-sig")
        except UnicodeDecodeError:
            pass
    raise BusinessRuleError("The file is not UTF-8 text. Save it as 'CSV UTF-8' and try again.")


def _read_header(reader) -> list[str]:
    header = [name.strip().lower() for name in next(reader, [])]
    if not any(header):
        raise BusinessRuleError("The file is empty")
    missing = [name for name in REQUIRED_COLUMNS if name not in header]
    if missing:
        hint = " Columns must be separated by commas." if ";" in header[0] else ""
        raise BusinessRuleError(f"Missing column(s): {', '.join(missing)}.{hint}")
    repeated = sorted({name for name in header if name and header.count(name) > 1})
    if repeated:
        raise BusinessRuleError(f"Column(s) appear more than once: {', '.join(repeated)}")
    return header


def _parse_row(
    line: int,
    header: list[str],
    values: list[str],
    products: Mapping[str, int],
    today: date,
    problems: list[str],
) -> SaleRow | None:
    if len(values) != len(header):
        problems.append(f"Expected {len(header)} values but found {len(values)}")
        return None
    record = {name: value.strip() for name, value in zip(header, values, strict=True)}

    sale_date = _parse_date(record["date"], today, problems)

    name = record["product_name"]
    product_id = products.get(name.lower())
    if not name:
        problems.append("product_name is missing")
    elif product_id is None:
        problems.append(f"Unknown product '{_shorten(name)}'. Add it under Products first.")

    quantity = _parse_number(record["quantity_sold"], "quantity_sold", 3, MAX_QUANTITY, problems)
    unit_price = None
    if record.get("unit_price"):
        unit_price = _parse_number(record["unit_price"], "unit_price", 2, MAX_PRICE, problems)

    if problems:
        return None
    return SaleRow(line, product_id, name, sale_date, quantity, unit_price)


def _parse_date(text: str, today: date, problems: list[str]) -> date | None:
    if not text:
        problems.append("date is missing")
        return None
    try:
        if not _ISO_DATE.fullmatch(text):
            raise ValueError
        value = date.fromisoformat(text)
    except ValueError:
        problems.append(f"'{_shorten(text)}' is not a date in YYYY-MM-DD form")
        return None
    if value > today:
        problems.append(f"date {text} is in the future")
    elif value < EARLIEST_DATE:
        problems.append(f"date {text} is before {EARLIEST_DATE.year}")
    return value


def _parse_number(
    text: str, column: str, places: int, maximum: Decimal, problems: list[str]
) -> Decimal | None:
    if not text:
        problems.append(f"{column} is missing")
        return None
    try:
        value = Decimal(text)
    except InvalidOperation:
        value = None
    if value is None or not value.is_finite():
        problems.append(f"{column} '{_shorten(text)}' is not a number")
    elif value < 0:
        problems.append(f"{column} cannot be negative")
    elif value > maximum:
        problems.append(f"{column} is too large")
    elif value != round(value, places):
        problems.append(f"{column} allows at most {places} decimal places")
    return value


def _resolve_repeats(rows: list[SaleRow]) -> tuple[list[SaleRow], list[Issue]]:
    """Handle several rows for the same product and day.

    Identical rows are duplicates and one is kept. Differing rows are ambiguous (a typo, or
    one row per transaction), so none is kept: guessing would corrupt the demand history.
    """
    groups: dict[tuple[int, date], list[SaleRow]] = defaultdict(list)
    for row in rows:
        groups[row.product_id, row.sale_date].append(row)

    kept: list[SaleRow] = []
    issues: list[Issue] = []
    for group in groups.values():
        first = group[0]
        if all((r.quantity, r.unit_price) == (first.quantity, first.unit_price) for r in group):
            kept.append(first)
            issues += [
                Issue(r.row, IssueKind.DUPLICATE, f"Same as row {first.row}") for r in group[1:]
            ]
            continue
        lines = ", ".join(str(r.row) for r in group)
        message = (
            f"Rows {lines} give different values for '{_shorten(first.product_name)}' on "
            f"{first.sale_date}. Combine them into one daily total."
        )
        issues += [Issue(r.row, IssueKind.ERROR, message) for r in group]
    return kept, issues


def _shorten(text: str, limit: int = 60) -> str:
    return text if len(text) <= limit else f"{text[:limit]}…"
