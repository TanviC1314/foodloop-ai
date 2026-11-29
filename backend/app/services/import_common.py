"""What the sales and stock importers do around their parsing."""

from collections.abc import Sequence
from dataclasses import asdict
from pathlib import PurePosixPath
from typing import TypeVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.models.business import Business
from app.models.imports import ImportReportMixin
from app.models.user import User
from app.services.csv_common import Issue, IssueKind

MAX_STORED_ISSUES = 200

ImportT = TypeVar("ImportT", bound=ImportReportMixin)


def lock_imports(db: Session, business: Business) -> None:
    """One import per business at a time, so duplicate checks cannot race."""
    db.execute(
        select(Business.id).where(Business.id == business.id).with_for_update(key_share=True)
    )


def report_fields(
    business: Business,
    user: User,
    filename: str,
    rows_total: int,
    rows_imported: int,
    issues: Sequence[Issue],
    ignored_columns: list[str],
) -> dict:
    """The columns every import record has."""
    ordered = sorted(issues, key=lambda issue: issue.row)
    rejected = sum(issue.kind == IssueKind.ERROR for issue in ordered)
    return {
        "business_id": business.id,
        "uploaded_by": user.id,
        "filename": _clean_filename(filename),
        "rows_total": rows_total,
        "rows_imported": rows_imported,
        "rows_duplicate": len(ordered) - rejected,
        "rows_rejected": rejected,
        "ignored_columns": ignored_columns,
        "issues": [asdict(issue) for issue in ordered[:MAX_STORED_ISSUES]],
        "issues_truncated": len(ordered) > MAX_STORED_ISSUES,
    }


def list_imports(
    db: Session, model: type[ImportT], business: Business, limit: int = 20
) -> list[ImportT]:
    query = (
        select(model).where(model.business_id == business.id).order_by(model.id.desc()).limit(limit)
    )
    return list(db.scalars(query))


def get_import(db: Session, model: type[ImportT], business: Business, import_id: int) -> ImportT:
    record = db.scalar(select(model).where(model.id == import_id, model.business_id == business.id))
    if record is None:
        raise NotFoundError("Import not found")
    return record


def _clean_filename(filename: str) -> str:
    name = PurePosixPath(filename.replace("\\", "/")).name
    printable = "".join(character for character in name if character.isprintable())
    return printable[:255] or "upload.csv"
