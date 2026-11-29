"""Reading and checking CSV uploads, shared by the sales and stock importers.

A file that cannot be read at all raises `BusinessRuleError`. Problems with individual
rows become `Issue`s, so one bad row does not block the good ones.
"""

import csv
import io
import re
from collections import defaultdict
from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Protocol, TypeVar

from app.core.errors import BusinessRuleError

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
class Record:
    """One non-blank data row. `values` is None if it has the wrong number of fields."""

    line: int
    values: dict[str, str] | None
    field_count: int


@dataclass(frozen=True)
class CsvFile:
    records: list[Record]
    columns: list[str]

    def ignored_columns(self, known: Sequence[str]) -> list[str]:
        return [name for name in self.columns if name and name not in known]

    def wrong_length(self, record: Record) -> str:
        return f"Expected {len(self.columns)} values but found {record.field_count}"


def read_csv(content: bytes, required: Sequence[str]) -> CsvFile:
    """Row numbers are file line numbers, so the header is line 1."""
    reader = csv.reader(io.StringIO(_decode(content), newline=""), strict=True)
    try:
        header = _read_header(reader, required)
        records = []
        for values in reader:
            if not any(value.strip() for value in values):
                continue
            named = None
            if len(values) == len(header):
                named = {name: value.strip() for name, value in zip(header, values, strict=True)}
            records.append(Record(reader.line_num, named, len(values)))
            if len(records) > MAX_ROWS:
                raise BusinessRuleError(f"The file has more than {MAX_ROWS:,} rows. Split it up.")
    except csv.Error as error:
        raise BusinessRuleError(
            f"The file is not a valid CSV (line {reader.line_num}: {error})"
        ) from error

    if not records:
        raise BusinessRuleError("The file has a header but no data rows")
    return CsvFile(records, header)


def _decode(content: bytes) -> str:
    if len(content) > MAX_BYTES:
        raise BusinessRuleError("The file is larger than 2 MB. Split it up.")
    if b"\x00" not in content:
        try:
            return content.decode("utf-8-sig")
        except UnicodeDecodeError:
            pass
    raise BusinessRuleError("The file is not UTF-8 text. Save it as 'CSV UTF-8' and try again.")


def _read_header(reader, required: Sequence[str]) -> list[str]:
    header = [name.strip().lower() for name in next(reader, [])]
    if not any(header):
        raise BusinessRuleError("The file is empty")
    missing = [name for name in required if name not in header]
    if missing:
        hint = " Columns must be separated by commas." if ";" in header[0] else ""
        raise BusinessRuleError(f"Missing column(s): {', '.join(missing)}.{hint}")
    repeated = sorted({name for name in header if name and header.count(name) > 1})
    if repeated:
        raise BusinessRuleError(f"Column(s) appear more than once: {', '.join(repeated)}")
    return header


def parse_date(text: str, column: str, problems: list[str]) -> date | None:
    if not text:
        problems.append(f"{column} is missing")
        return None
    try:
        if not _ISO_DATE.fullmatch(text):
            raise ValueError
        value = date.fromisoformat(text)
    except ValueError:
        problems.append(f"{column} '{shorten(text)}' is not a date in YYYY-MM-DD form")
        return None
    if value < EARLIEST_DATE:
        problems.append(f"{column} {text} is before {EARLIEST_DATE.year}")
    return value


def parse_number(
    text: str, column: str, places: int, maximum: Decimal, problems: list[str]
) -> Decimal | None:
    """A non-negative number with at most `places` decimals."""
    if not text:
        problems.append(f"{column} is missing")
        return None
    try:
        value = Decimal(text)
    except InvalidOperation:
        value = None
    if value is None or not value.is_finite():
        problems.append(f"{column} '{shorten(text)}' is not a number")
    elif value < 0:
        problems.append(f"{column} cannot be negative")
    elif value > maximum:
        problems.append(f"{column} is too large")
    elif value != round(value, places):
        problems.append(f"{column} allows at most {places} decimal places")
    return value


class _Row(Protocol):
    row: int


RowT = TypeVar("RowT", bound=_Row)


def resolve_repeats(
    rows: list[RowT],
    key: Callable[[RowT], Hashable],
    value: Callable[[RowT], Hashable],
    describe: Callable[[RowT], str],
    advice: str,
) -> tuple[list[RowT], list[Issue]]:
    """Handle several rows about the same thing.

    Identical rows are duplicates and one is kept. Differing rows are ambiguous, so none
    is kept: guessing would put wrong figures into the records.
    """
    groups: dict[Hashable, list[RowT]] = defaultdict(list)
    for row in rows:
        groups[key(row)].append(row)

    kept: list[RowT] = []
    issues: list[Issue] = []
    for group in groups.values():
        first = group[0]
        if all(value(row) == value(first) for row in group):
            kept.append(first)
            issues += [
                Issue(row.row, IssueKind.DUPLICATE, f"Same as row {first.row}") for row in group[1:]
            ]
            continue
        lines = ", ".join(str(row.row) for row in group)
        message = f"Rows {lines} give different values for {describe(first)}. {advice}"
        issues += [Issue(row.row, IssueKind.ERROR, message) for row in group]
    return kept, issues


def shorten(text: str, limit: int = 60) -> str:
    return text if len(text) <= limit else f"{text[:limit]}…"
