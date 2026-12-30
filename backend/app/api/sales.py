from typing import Annotated

from fastapi import APIRouter, Query, UploadFile, status

from app.api.deps import CurrentBusiness, CurrentOwner, DbSession
from app.models.sales import Sale, SalesImport
from app.schemas.imports import ImportReportResponse, ImportSummaryResponse
from app.schemas.sales import SaleResponse, SaleUpdateRequest
from app.services import sales_service
from app.services.csv_common import MAX_BYTES

router = APIRouter(prefix="/sales", tags=["sales"])


@router.post("/imports", response_model=ImportReportResponse, status_code=status.HTTP_201_CREATED)
def import_sales(
    file: UploadFile, db: DbSession, business: CurrentBusiness, user: CurrentOwner
) -> SalesImport:
    """Upload a CSV with columns `date`, `product_name`, `quantity_sold` and optionally
    `unit_price` and `sold_out` (yes or no). Valid new rows are saved; the response reports
    every other row."""
    # One byte over the limit is enough for the parser to reject an oversized file.
    content = file.file.read(MAX_BYTES + 1)
    return sales_service.import_sales(db, business, user, file.filename or "", content)


@router.get("/imports", response_model=list[ImportSummaryResponse])
def list_imports(db: DbSession, business: CurrentBusiness) -> list[SalesImport]:
    return sales_service.list_imports(db, business)


@router.get("/imports/{import_id}", response_model=ImportReportResponse)
def get_import(import_id: int, db: DbSession, business: CurrentBusiness) -> SalesImport:
    return sales_service.get_import(db, business, import_id)


@router.get("", response_model=list[SaleResponse])
def list_sales(
    db: DbSession,
    business: CurrentBusiness,
    product_id: int | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[SaleResponse]:
    return [_view(sale) for sale in sales_service.list_sales(db, business, product_id, limit)]


@router.patch("/{sale_id}", response_model=SaleResponse)
def update_sale(
    sale_id: int, data: SaleUpdateRequest, db: DbSession, business: CurrentBusiness
) -> SaleResponse:
    """Mark, or unmark, a day on which the product sold out."""
    return _view(sales_service.set_sold_out(db, business, sale_id, data.sold_out))


def _view(sale: Sale) -> SaleResponse:
    return SaleResponse(
        id=sale.id,
        product_id=sale.product_id,
        product_name=sale.product.name,
        sale_date=sale.sale_date,
        quantity=sale.quantity,
        unit_price=sale.unit_price,
        sold_out=sale.sold_out,
    )
