from datetime import date, datetime
from decimal import Decimal

from app.schemas.common import ResponseModel
from app.services.sales_csv import IssueKind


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


class SaleResponse(ResponseModel):
    id: int
    product_id: int
    product_name: str
    sale_date: date
    quantity: Decimal
    unit_price: Decimal | None
