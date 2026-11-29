from fastapi import APIRouter, UploadFile, status

from app.api.deps import CurrentBusiness, CurrentOwner, DbSession
from app.models.imports import StockImport
from app.schemas.imports import ImportSummaryResponse, StockImportReportResponse
from app.services import import_common, stock_import_service
from app.services.csv_common import MAX_BYTES

router = APIRouter(prefix="/inventory/imports", tags=["inventory"])


@router.post("", response_model=StockImportReportResponse, status_code=status.HTTP_201_CREATED)
def import_stock(
    file: UploadFile, db: DbSession, business: CurrentBusiness, user: CurrentOwner
) -> StockImport:
    """Upload a CSV with columns `product_name`, `quantity`, `received_date`, `expiry_date`.

    To create products that do not exist yet, also give `category`, `unit`, `unit_price`,
    `storage` and optionally `donatable`. Rows already recorded are not added again."""
    content = file.file.read(MAX_BYTES + 1)
    return stock_import_service.import_stock(db, business, user, file.filename or "", content)


@router.get("", response_model=list[ImportSummaryResponse])
def list_imports(db: DbSession, business: CurrentBusiness) -> list[StockImport]:
    return import_common.list_imports(db, StockImport, business)


@router.get("/{import_id}", response_model=StockImportReportResponse)
def get_import(import_id: int, db: DbSession, business: CurrentBusiness) -> StockImport:
    return import_common.get_import(db, StockImport, business, import_id)
