from datetime import date
from decimal import Decimal

from app.schemas.common import RequestModel, ResponseModel


class SaleUpdateRequest(RequestModel):
    sold_out: bool


class SaleResponse(ResponseModel):
    id: int
    product_id: int
    product_name: str
    sale_date: date
    quantity: Decimal
    unit_price: Decimal | None
    sold_out: bool
