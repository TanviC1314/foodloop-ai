from datetime import date
from decimal import Decimal

from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session, contains_eager

from app.core import clock
from app.core.errors import BusinessRuleError, ConflictError, NotFoundError
from app.models.business import Business
from app.models.donation import ACTIVE_STATUSES, DonationListing
from app.models.inventory import InventoryBatch, InventoryMovement, MovementType, Product
from app.models.user import User
from app.schemas.inventory import (
    BatchCreateRequest,
    BatchUpdateRequest,
    MovementRequest,
)
from app.services import product_service


def list_batches(
    db: Session, business: Business, product_id: int | None = None
) -> list[InventoryBatch]:
    """Batches still on the shelf, soonest expiry first."""
    query = (
        select(InventoryBatch)
        .join(InventoryBatch.product)
        .options(contains_eager(InventoryBatch.product))
        .where(
            Product.business_id == business.id,
            InventoryBatch.removed_at.is_(None),
            InventoryBatch.quantity > 0,
        )
        .order_by(InventoryBatch.expiry_date, InventoryBatch.id)
    )
    if product_id is not None:
        query = query.where(InventoryBatch.product_id == product_id)
    return list(db.scalars(query))


def create_batch(
    db: Session, business: Business, user: User, data: BatchCreateRequest
) -> InventoryBatch:
    _check_dates(data.received_date, data.expiry_date)
    product = product_service.get_product(db, business, data.product_id, lock=True)
    batch = InventoryBatch(
        product=product,
        quantity=Decimal(0),
        received_date=data.received_date,
        expiry_date=data.expiry_date,
    )
    db.add(batch)
    db.flush()
    apply_movement(db, batch, user.id, MovementType.RECEIVED, data.quantity)
    db.commit()
    return batch


def update_batch(
    db: Session, business: Business, batch_id: int, data: BatchUpdateRequest
) -> InventoryBatch:
    _check_dates(data.received_date, data.expiry_date)
    batch = lock_batch(db, business, batch_id)
    if data.expiry_date != batch.expiry_date:
        _refuse_if_listed(db, batch)
    batch.received_date = data.received_date
    batch.expiry_date = data.expiry_date
    db.commit()
    return batch


def record_movement(
    db: Session, business: Business, user: User, batch_id: int, data: MovementRequest
) -> InventoryBatch:
    batch = lock_batch(db, business, batch_id)
    delta = -data.quantity if data.movement_type == MovementType.WASTE else data.quantity
    apply_movement(db, batch, user.id, data.movement_type, delta, data.reason)
    db.commit()
    return batch


def remove_batch(db: Session, business: Business, user: User, batch_id: int) -> None:
    """Take a batch off the shelf. The batch and its history are kept."""
    batch = lock_batch(db, business, batch_id)
    _refuse_if_listed(db, batch)
    apply_movement(db, batch, user.id, MovementType.REMOVAL, -batch.quantity)
    batch.removed_at = func.now()
    db.commit()


def list_movements(
    db: Session, business: Business, batch_id: int | None = None, limit: int = 50
) -> list[InventoryMovement]:
    query = (
        select(InventoryMovement)
        .join(InventoryMovement.batch)
        .join(InventoryBatch.product)
        .options(contains_eager(InventoryMovement.batch).contains_eager(InventoryBatch.product))
        .where(Product.business_id == business.id)
        .order_by(InventoryMovement.created_at.desc(), InventoryMovement.id.desc())
        .limit(limit)
    )
    if batch_id is not None:
        query = query.where(InventoryMovement.batch_id == batch_id)
    return list(db.scalars(query))


def lock_batch(db: Session, business: Business, batch_id: int) -> InventoryBatch:
    """Load a batch of this business, holding a row lock until the transaction ends."""
    batch = db.scalar(
        select(InventoryBatch)
        .join(InventoryBatch.product)
        .where(
            InventoryBatch.id == batch_id,
            InventoryBatch.removed_at.is_(None),
            Product.business_id == business.id,
        )
        .with_for_update(of=InventoryBatch)
    )
    if batch is None:
        raise NotFoundError("Stock batch not found")
    return batch


def _refuse_if_listed(db: Session, batch: InventoryBatch) -> None:
    listed = db.scalar(
        select(
            exists().where(
                DonationListing.batch_id == batch.id,
                DonationListing.status.in_(ACTIVE_STATUSES),
            )
        )
    )
    if listed:
        raise ConflictError("Cancel this batch's donation listing first")


def apply_movement(
    db: Session,
    batch: InventoryBatch,
    user_id: int | None,
    movement_type: MovementType,
    delta: Decimal,
    reason: str | None = None,
) -> None:
    """The only place a batch quantity changes."""
    new_quantity = batch.quantity + delta
    if new_quantity < 0:
        raise BusinessRuleError(f"Only {batch.quantity.normalize():f} left in this batch")
    batch.quantity = new_quantity
    db.add(
        InventoryMovement(
            batch_id=batch.id,
            user_id=user_id,
            movement_type=movement_type,
            quantity_delta=delta,
            quantity_after=new_quantity,
            reason=reason,
        )
    )


def _check_dates(received_date: date, expiry_date: date) -> None:
    if received_date > clock.today():
        raise BusinessRuleError("The received date cannot be in the future")
    if expiry_date < received_date:
        raise BusinessRuleError("The expiry date cannot be before the received date")
