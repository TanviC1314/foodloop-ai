from fastapi import APIRouter, status

from app.api.deps import CurrentBusiness, CurrentCharity, CurrentOwner, DbSession
from app.models.donation import DonationListing
from app.schemas.donation import (
    AvailableDonationResponse,
    DonationCancelRequest,
    DonationCreateRequest,
    DonationResponse,
    StatusChangeResponse,
)
from app.services import donation_service

router = APIRouter(prefix="/donations", tags=["donations"])


def _food(listing: DonationListing) -> dict:
    product = listing.batch.product
    return {
        "id": listing.id,
        "product_name": product.name,
        "category": product.category,
        "storage": product.storage,
        "unit": product.unit,
        "quantity": listing.quantity,
        "expiry_date": listing.batch.expiry_date,
        "pickup_from": listing.pickup_from,
        "pickup_until": listing.pickup_until,
        "notes": listing.notes,
    }


def _donor_view(listing: DonationListing) -> DonationResponse:
    return DonationResponse(
        **_food(listing),
        batch_id=listing.batch_id,
        status=listing.status,
        created_at=listing.created_at,
        history=[
            StatusChangeResponse(
                from_status=change.from_status,
                to_status=change.to_status,
                changed_by=change.user.full_name if change.user else None,
                note=change.note,
                created_at=change.created_at,
            )
            for change in listing.history
        ],
    )


@router.post("", response_model=DonationResponse, status_code=status.HTTP_201_CREATED)
def create_donation(
    data: DonationCreateRequest, db: DbSession, business: CurrentBusiness, user: CurrentOwner
) -> DonationResponse:
    """List part of a stock batch for donation. The quantity is set aside immediately."""
    return _donor_view(donation_service.create_listing(db, business, user, data))


@router.get("", response_model=list[DonationResponse])
def list_donations(db: DbSession, business: CurrentBusiness) -> list[DonationResponse]:
    return [_donor_view(listing) for listing in donation_service.list_listings(db, business)]


# Declared before /{listing_id} so that "available" is not read as an id.
@router.get("/available", response_model=list[AvailableDonationResponse])
def list_available_donations(
    db: DbSession, charity: CurrentCharity
) -> list[AvailableDonationResponse]:
    """Open listings, soonest pickup deadline first. Not yet filtered to what suits you."""
    return [
        AvailableDonationResponse(
            **_food(listing), business_name=listing.business.name, city=listing.business.city
        )
        for listing in donation_service.list_available(db)
    ]


@router.get("/{listing_id}", response_model=DonationResponse)
def get_donation(listing_id: int, db: DbSession, business: CurrentBusiness) -> DonationResponse:
    return _donor_view(donation_service.get_listing(db, business, listing_id))


@router.post("/{listing_id}/cancel", response_model=DonationResponse)
def cancel_donation(
    listing_id: int,
    data: DonationCancelRequest,
    db: DbSession,
    business: CurrentBusiness,
    user: CurrentOwner,
) -> DonationResponse:
    listing = donation_service.cancel_listing(db, business, user, listing_id, data.reason)
    return _donor_view(listing)
