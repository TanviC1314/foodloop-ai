"""The charity's side of a donation."""

from fastapi import APIRouter, status

from app.api.deps import CurrentCharity, CurrentCharityUser, DbSession
from app.core import clock
from app.models.charity import Charity
from app.models.donation import DonationRequest, RequestStatus
from app.schemas.donation import ClaimResponse, DonationCancelRequest, ScheduleRequest
from app.services import collection_service
from app.services.matching import collection_slots

router = APIRouter(tags=["collections"])


def _view(claim: DonationRequest, charity: Charity) -> ClaimResponse:
    listing = claim.listing
    product = listing.batch.product
    held = claim.status == RequestStatus.ACTIVE
    slots = []
    if held and listing.status in collection_service.HELD:
        slots = collection_slots(
            max(listing.pickup_from, clock.now()),
            listing.pickup_until,
            charity.collect_from,
            charity.collect_until,
            clock.zone(),
        )
    return ClaimResponse(
        id=listing.id,
        product_name=product.name,
        category=product.category,
        storage=product.storage,
        unit=product.unit,
        quantity=listing.quantity,
        expiry_date=listing.batch.expiry_date,
        pickup_from=listing.pickup_from,
        pickup_until=listing.pickup_until,
        notes=listing.notes,
        request_status=claim.status,
        status=listing.status if held else None,
        business_name=listing.business.name,
        city=listing.business.city,
        address=listing.business.address if held else None,
        scheduled_at=claim.schedule.scheduled_at if claim.schedule else None,
        collector_name=claim.schedule.collector_name if claim.schedule else None,
        first_collection_from=slots[0].start if slots else None,
        overdue=held and collection_service.is_overdue(listing),
        closing_note=claim.closing_note,
    )


@router.post(
    "/donations/{listing_id}/accept",
    response_model=ClaimResponse,
    status_code=status.HTTP_201_CREATED,
)
def accept_donation(
    listing_id: int, db: DbSession, charity: CurrentCharity, user: CurrentCharityUser
) -> ClaimResponse:
    return _view(collection_service.accept(db, charity, user, listing_id), charity)


@router.get("/claims", response_model=list[ClaimResponse])
def list_claims(db: DbSession, charity: CurrentCharity) -> list[ClaimResponse]:
    return [_view(claim, charity) for claim in collection_service.list_claims(db, charity)]


@router.post("/claims/{listing_id}/schedule", response_model=ClaimResponse)
def schedule_collection(
    listing_id: int,
    data: ScheduleRequest,
    db: DbSession,
    charity: CurrentCharity,
    user: CurrentCharityUser,
) -> ClaimResponse:
    return _view(collection_service.schedule(db, charity, user, listing_id, data), charity)


@router.post("/claims/{listing_id}/withdraw", response_model=ClaimResponse)
def withdraw_claim(
    listing_id: int,
    data: DonationCancelRequest,
    db: DbSession,
    charity: CurrentCharity,
    user: CurrentCharityUser,
) -> ClaimResponse:
    claim = collection_service.withdraw(db, charity, user, listing_id, data.reason)
    return _view(claim, charity)


@router.post("/claims/{listing_id}/confirm-collection", response_model=ClaimResponse)
def confirm_collection(
    listing_id: int, db: DbSession, charity: CurrentCharity, user: CurrentCharityUser
) -> ClaimResponse:
    return _view(collection_service.confirm_collection(db, charity, user, listing_id), charity)
