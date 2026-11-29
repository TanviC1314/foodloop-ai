"""The report returned for a CSV upload."""

from datetime import datetime

from app.schemas.common import ResponseModel
from app.services.csv_common import IssueKind


class ImportIssueResponse(ResponseModel):
    row: int
    kind: IssueKind
    message: str


class ImportSummaryResponse(ResponseModel):
    id: int
    filename: str
    created_at: datetime
    rows_total: int
    rows_imported: int
    rows_duplicate: int
    rows_rejected: int


class ImportReportResponse(ImportSummaryResponse):
    ignored_columns: list[str]
    issues: list[ImportIssueResponse]
    issues_truncated: bool


class StockImportReportResponse(ImportReportResponse):
    products_created: list[str]
