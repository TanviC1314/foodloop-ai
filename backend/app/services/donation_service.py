"""Donation listings and the stock set aside for them.

Listing food moves it out of the batch at once, so it cannot be sold, wasted or listed a
second time. Cancelling or expiring a listing moves it back.

Locks are always taken in the same order to avoid deadlocks: product, then batch when
creating; listing, then batch or charity when changing a listing.
"""

from sqlalchemy import Select, select
from sqlalchemy.orm import Session, contains_eager, selectinload

from app.core import clock
from app.core.errors import BusinessRuleError, ConflictError, NotFoundError
from app.models.business import Business
from app.models.donation import (
    ACTIVE_STATUSES,
    DonationListing,
    DonationRequest,
    DonationStatus,
    DonationStatusHistory,
    RequestStatus,
)
from app.models.inventory import InventoryBatch, MovementType, Product, Unit
from app.models.user import User
from app.schemas.donation import DonationCreateRequest
from app.services import auth_service, inventory_service, notification_service, product_service

_WHOLE_UNITS = {Unit.UNIT, Unit.PACK}


def create_listing(
    db: Session, business: Business, user: User, data: DonationCreateRequest
) -> DonationListing:
    auth_service.require_active(db, user.id)
    product_id = db.scalar(
        select(InventoryBatch.product_id)
        .join(InventoryBatch.product)
        .where(InventoryBatch.id == data.batch_id, Product.business_id == business.id)
    )
    if product_id is None:
        raise NotFoundError("Stock batch not found")
    product = product_service.get_product(db, business, product_id, lock=True)
    batch = inventory_service.lock_batch(db, business, data.batch_id)
    _check_can_donate(product, batch, data)

    inventory_service.apply_movement(
        db, batch, user.id, MovementType.DONATION_RESERVED, -data.quantity, "Listed for donation"
    )
    listing = DonationListing(
        business=business,
        batch=batch,
        created_by=user.id,
        quantity=data.quantity,
        status=DonationStatus.AVAILABLE,
        pickup_from=data.pickup_from,
        pickup_until=data.pickup_until,
        notes=data.notes,
        history=[
            DonationStatusHistory(
                to_status=DonationStatus.AVAILABLE,
                changed_by=user.id,
                note="Food safety confirmed",
                created_at=clock.now(),
            )
        ],
    )
    db.add(listing)
    db.flush()
    notification_service.listing_opened(db, listing)
    db.commit()
    return get_listing(db, business, listing.id)


def lock_listing(db: Session, listing_id: int) -> DonationListing | None:
    """Load a listing, holding a row lock so that only one change happens at a time."""
    return db.scalar(
        select(DonationListing)
        .where(DonationListing.id == listing_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def lock_own_listing(db: Session, business: Business, listing_id: int) -> DonationListing:
    listing = lock_listing(db, listing_id)
    if listing is None or listing.business_id != business.id:
        raise NotFoundError("Donation listing not found")
    return listing


def cancel_listing(
    db: Session, business: Business, user: User, listing_id: int, reason: str | None
) -> DonationListing:
    listing = lock_own_listing(db, business, listing_id)
    if listing.status not in ACTIVE_STATUSES:
        raise ConflictError(f"A listing that is {_words(listing.status)} cannot be cancelled")
    claim = listing.active_request
    if claim:
        if not reason:
            raise BusinessRuleError("A charity has accepted this, so give them a reason")
        claim.status = RequestStatus.CANCELLED
        claim.closing_note = reason
        notification_service.cancelled(db, listing, claim.charity, reason)
    release(db, listing, DonationStatus.CANCELLED, user.id, reason or None)
    db.commit()
    return get_listing(db, business, listing.id)


def expire_due_listings(db: Session) -> int:
    """Close listings nobody took before their pickup window ended. Safe to call often."""
    due = list(
        db.scalars(
            select(DonationListing)
            .where(
                DonationListing.status == DonationStatus.AVAILABLE,
                DonationListing.pickup_until <= clock.now(),
            )
            .order_by(DonationListing.batch_id, DonationListing.id)
            # Another request already expiring a listing will finish the job.
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
    )
    for listing in due:
        release(db, listing, DonationStatus.EXPIRED, None, "Pickup window ended")
    if due:
        db.commit()
    return len(due)


def list_listings(db: Session, business: Business, limit: int = 100) -> list[DonationListing]:
    query = (
        with_details(select(DonationListing))
        .where(DonationListing.business_id == business.id)
        .order_by(DonationListing.id.desc())
        .limit(limit)
    )
    return list(db.scalars(query).unique())


def get_listing(db: Session, business: Business, listing_id: int) -> DonationListing:
    query = (
        with_details(select(DonationListing))
        .where(DonationListing.id == listing_id, DonationListing.business_id == business.id)
        .execution_options(populate_existing=True)
    )
    listing = db.scalars(query).unique().one_or_none()
    if listing is None:
        raise NotFoundError("Donation listing not found")
    return listing


def list_available(db: Session) -> list[DonationListing]:
    """Open listings from every business, the most urgent first."""
    query = (
        with_details(select(DonationListing))
        .where(
            DonationListing.status == DonationStatus.AVAILABLE,
            DonationListing.pickup_until > clock.now(),
        )
        .order_by(DonationListing.pickup_until, DonationListing.id)
    )
    return list(db.scalars(query).unique())


def with_details(query: Select) -> Select:
    return (
        query.join(DonationListing.batch)
        .join(InventoryBatch.product)
        .join(DonationListing.business)
        .options(
            contains_eager(DonationListing.batch).contains_eager(InventoryBatch.product),
            contains_eager(DonationListing.business),
            selectinload(DonationListing.history).selectinload(DonationStatusHistory.user),
            selectinload(DonationListing.requests).selectinload(DonationRequest.charity),
            selectinload(DonationListing.requests).selectinload(DonationRequest.schedule),
        )
    )


def _check_can_donate(product: Product, batch: InventoryBatch, data: DonationCreateRequest) -> None:
    if not product.is_donatable:
        raise BusinessRuleError(f"'{product.name}' is marked as not donatable")
    if batch.expiry_date < clock.today():
        raise BusinessRuleError("Expired food cannot be donated")
    if data.pickup_until <= clock.now():
        raise BusinessRuleError("The pickup window has already ended")
    if clock.local_date(data.pickup_until) > batch.expiry_date:
        raise BusinessRuleError(f"Pickup must end by the expiry date, {batch.expiry_date}")
    if product.unit in _WHOLE_UNITS and data.quantity != data.quantity.to_integral_value():
        raise BusinessRuleError(f"'{product.name}' can only be donated in whole {product.unit}s")


def release(
    db: Session,
    listing: DonationListing,
    status: DonationStatus,
    user_id: int | None,
    note: str | None,
) -> None:
    """Return reserved food to its batch and record why."""
    batch = db.scalar(
        select(InventoryBatch)
        .where(InventoryBatch.id == listing.batch_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    inventory_service.apply_movement(
        db,
        batch,
        user_id,
        MovementType.DONATION_RELEASED,
        listing.quantity,
        f"Listing {status.value}",
    )
    record_status(db, listing, status, user_id, note)


def record_status(
    db: Session,
    listing: DonationListing,
    status: DonationStatus,
    user_id: int | None,
    note: str | None = None,
) -> None:
    """The only place a listing's status changes: every change leaves a history entry."""
    db.add(
        DonationStatusHistory(
            listing_id=listing.id,
            from_status=listing.status,
            to_status=status,
            changed_by=user_id,
            note=note[:255] if note else None,
            created_at=clock.now(),
        )
    )
    listing.status = status


def _words(status: DonationStatus) -> str:
    return status.value.replace("_", " ")
