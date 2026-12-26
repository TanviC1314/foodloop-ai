from fastapi import APIRouter, status

from app.api.deps import CurrentBusiness, CurrentOwner, DbSession, VerifiedCharity
from app.models.donation import DonationListing, DonationStatusHistory
from app.models.user import UserRole
from app.schemas.donation import (
    AvailableDonationResponse,
    AvailableDonationsResponse,
    CharityMatchResponse,
    CollectionResponse,
    DonationCancelRequest,
    DonationCreateRequest,
    DonationResponse,
    ListingMatchesResponse,
    MatchResponse,
    ScorePartResponse,
    StatusChangeResponse,
)
from app.services import (
    collection_service,
    donation_service,
    match_service,
    moderation_service,
)
from app.services.matching import Match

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


def _actor(change: DonationStatusHistory, listing: DonationListing) -> str | None:
    """The shop's own people by name; a charity by its organisation name."""
    if change.user is None:
        return None
    if change.user.role == UserRole.ADMIN:
        return "FoodLoop administrator"
    for claim in listing.requests:
        if claim.charity.user_id == change.changed_by:
            return claim.charity.name
    return change.user.full_name


def _collection(listing: DonationListing) -> CollectionResponse | None:
    claim = listing.active_request
    if claim is None:
        return None
    return CollectionResponse(
        charity_name=claim.charity.name,
        address=claim.charity.address,
        city=claim.charity.city,
        scheduled_at=claim.schedule.scheduled_at if claim.schedule else None,
        collector_name=claim.schedule.collector_name if claim.schedule else None,
    )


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
                changed_by=_actor(change, listing),
                note=change.note,
                created_at=change.created_at,
            )
            for change in listing.history
        ],
        collection=_collection(listing),
        overdue=collection_service.is_overdue(listing),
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


def _why(match: Match) -> dict:
    return {
        "reasons": list(match.reasons),
        "first_collection_from": match.first_slot.start,
        "first_collection_until": match.first_slot.end,
        "distance_km": None if match.distance_km is None else round(match.distance_km, 1),
    }


# Declared before /{listing_id} so that "available" is not read as an id.
@router.get("/available", response_model=AvailableDonationsResponse)
def list_available_donations(db: DbSession, charity: VerifiedCharity) -> AvailableDonationsResponse:
    """Open listings this charity can take, soonest pickup deadline first."""
    result = match_service.listings_for_charity(db, charity)
    reported = moderation_service.reported_listing_ids(db, charity)
    return AvailableDonationsResponse(
        listings=[
            AvailableDonationResponse(
                **_food(listing),
                business_name=listing.business.name,
                city=listing.business.city,
                match=MatchResponse(**_why(match)),
                reported=listing.id in reported,
            )
            for listing, match in result.found
        ],
        not_matched_count=result.not_matched_count,
        not_matched=result.not_matched,
    )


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


@router.get("/{listing_id}/matches", response_model=ListingMatchesResponse)
def list_matches(
    listing_id: int, db: DbSession, business: CurrentBusiness
) -> ListingMatchesResponse:
    """Charities able to take an open listing, ranked, with the reasons for each score."""
    result = match_service.charities_for_listing(db, business, listing_id)
    return ListingMatchesResponse(
        matches=[
            CharityMatchResponse(
                charity_id=charity.id,
                charity_name=charity.name,
                city=charity.city,
                score=match.score,
                score_parts=[ScorePartResponse.model_validate(p) for p in match.score_parts],
                **_why(match),
            )
            for charity, match in result.found
        ],
        not_matched_count=result.not_matched_count,
        not_matched=result.not_matched,
    )


@router.post("/{listing_id}/mark-collected", response_model=DonationResponse)
def mark_collected(
    listing_id: int, db: DbSession, business: CurrentBusiness, user: CurrentOwner
) -> DonationResponse:
    """The business confirms the food was picked up, if the charity has not."""
    return _donor_view(collection_service.mark_collected(db, business, user, listing_id))


@router.post("/{listing_id}/complete", response_model=DonationResponse)
def complete_donation(
    listing_id: int, db: DbSession, business: CurrentBusiness, user: CurrentOwner
) -> DonationResponse:
    return _donor_view(collection_service.complete(db, business, user, listing_id))
