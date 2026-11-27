from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentBusiness, CurrentOwner, DbSession
from app.core import clock
from app.models.inventory import InventoryBatch, InventoryMovement
from app.schemas.inventory import (
    BatchCreateRequest,
    BatchResponse,
    BatchUpdateRequest,
    MovementRequest,
    MovementResponse,
    ProductResponse,
)
from app.services import inventory_service
from app.services.expiry import days_to_expiry, expiry_status

router = APIRouter(prefix="/inventory", tags=["inventory"])


def _batch_response(batch: InventoryBatch) -> BatchResponse:
    today = clock.today()
    return BatchResponse(
        id=batch.id,
        product=ProductResponse.model_validate(batch.product),
        quantity=batch.quantity,
        received_date=batch.received_date,
        expiry_date=batch.expiry_date,
        days_to_expiry=days_to_expiry(batch.expiry_date, today),
        expiry_status=expiry_status(batch.expiry_date, today),
    )


def _movement_response(movement: InventoryMovement) -> MovementResponse:
    return MovementResponse(
        id=movement.id,
        batch_id=movement.batch_id,
        product_name=movement.batch.product.name,
        movement_type=movement.movement_type,
        quantity_delta=movement.quantity_delta,
        quantity_after=movement.quantity_after,
        reason=movement.reason,
        created_at=movement.created_at,
    )


@router.get("", response_model=list[BatchResponse])
def list_batches(
    db: DbSession, business: CurrentBusiness, product_id: int | None = None
) -> list[BatchResponse]:
    return [_batch_response(b) for b in inventory_service.list_batches(db, business, product_id)]


@router.post("", response_model=BatchResponse, status_code=status.HTTP_201_CREATED)
def create_batch(
    data: BatchCreateRequest, db: DbSession, business: CurrentBusiness, user: CurrentOwner
) -> BatchResponse:
    return _batch_response(inventory_service.create_batch(db, business, user, data))


@router.get("/movements", response_model=list[MovementResponse])
def list_movements(
    db: DbSession,
    business: CurrentBusiness,
    batch_id: int | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[MovementResponse]:
    movements = inventory_service.list_movements(db, business, batch_id, limit)
    return [_movement_response(m) for m in movements]


@router.put("/{batch_id}", response_model=BatchResponse)
def update_batch(
    batch_id: int, data: BatchUpdateRequest, db: DbSession, business: CurrentBusiness
) -> BatchResponse:
    return _batch_response(inventory_service.update_batch(db, business, batch_id, data))


@router.post("/{batch_id}/movements", response_model=BatchResponse)
def record_movement(
    batch_id: int,
    data: MovementRequest,
    db: DbSession,
    business: CurrentBusiness,
    user: CurrentOwner,
) -> BatchResponse:
    return _batch_response(inventory_service.record_movement(db, business, user, batch_id, data))


@router.delete("/{batch_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_batch(
    batch_id: int, db: DbSession, business: CurrentBusiness, user: CurrentOwner
) -> None:
    inventory_service.remove_batch(db, business, user, batch_id)
