from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, model_validator

from app.core import clock
from app.models.inventory import (
    MovementType,
    ProductCategory,
    StorageRequirement,
    Unit,
)
from app.schemas.common import RequestModel, ResponseModel, ShortText
from app.services.expiry import ExpiryStatus

Price = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]
PositiveQuantity = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=3)]
SignedQuantity = Annotated[Decimal, Field(max_digits=12, decimal_places=3)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class ProductRequest(RequestModel):
    name: ShortText
    category: ProductCategory
    unit: Unit
    unit_price: Price
    storage: StorageRequirement = StorageRequirement.AMBIENT
    is_donatable: bool = True


class ProductResponse(ResponseModel):
    id: int
    name: str
    category: ProductCategory
    unit: Unit
    unit_price: Decimal
    storage: StorageRequirement
    is_donatable: bool


class BatchCreateRequest(RequestModel):
    product_id: int
    quantity: PositiveQuantity
    expiry_date: date
    received_date: date = Field(default_factory=clock.today)


class BatchUpdateRequest(RequestModel):
    """Quantity is intentionally absent: it only changes through movements."""

    expiry_date: date
    received_date: date


class BatchResponse(ResponseModel):
    id: int
    product: ProductResponse
    quantity: Decimal
    received_date: date
    expiry_date: date
    days_to_expiry: int
    expiry_status: ExpiryStatus


class MovementRequest(RequestModel):
    """`waste` takes a positive quantity to discard; `adjustment` a signed correction."""

    movement_type: Literal[MovementType.WASTE, MovementType.ADJUSTMENT]
    quantity: SignedQuantity
    reason: Reason | None = None

    @model_validator(mode="after")
    def check_quantity_and_reason(self) -> Self:
        if self.movement_type == MovementType.WASTE and self.quantity <= 0:
            raise ValueError("Wasted quantity must be greater than zero")
        if self.movement_type == MovementType.ADJUSTMENT:
            if self.quantity == 0:
                raise ValueError("Adjustment cannot be zero")
            if not self.reason:
                raise ValueError("An adjustment needs a reason")
        return self


class MovementResponse(ResponseModel):
    id: int
    batch_id: int
    product_name: str
    movement_type: MovementType
    quantity_delta: Decimal
    quantity_after: Decimal
    reason: str | None
    created_at: datetime
