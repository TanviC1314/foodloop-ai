from datetime import date
from decimal import Decimal

from app.schemas.common import ResponseModel


class SaleResponse(ResponseModel):
    id: int
    product_id: int
    product_name: str
    sale_date: date
    quantity: Decimal
    unit_price: Decimal | None
