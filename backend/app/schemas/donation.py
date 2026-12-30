from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, StringConstraints, model_validator

from app.models.donation import DonationStatus, RequestStatus
from app.models.inventory import ProductCategory, StorageRequirement, Unit
from app.schemas.common import RequestModel, ResponseModel, ShortText
from app.schemas.inventory import PositiveQuantity
from app.services.matching import Blocker

Notes = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
CancelReason = Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)]


class DonationCreateRequest(RequestModel):
    batch_id: int
    quantity: PositiveQuantity
    pickup_from: AwareDatetime
    pickup_until: AwareDatetime
    notes: Notes | None = None  # for example allergens or where to collect
    # The business, not the software, decides that food is safe to give away.
    food_safety_confirmed: Literal[True]

    @model_validator(mode="after")
    def check_window(self) -> Self:
        if self.pickup_until <= self.pickup_from:
            raise ValueError("Pickup must end after it starts")
        return self


class DonationCancelRequest(RequestModel):
    reason: CancelReason | None = None


class ScheduleRequest(RequestModel):
    scheduled_at: AwareDatetime
    collector_name: ShortText


class StatusChangeResponse(ResponseModel):
    from_status: DonationStatus | None
    to_status: DonationStatus
    changed_by: str | None  # None: changed automatically
    note: str | None
    created_at: datetime


class FoodResponse(ResponseModel):
    """What is being offered. Shared by the donor's and the charity's views."""

    id: int
    product_name: str
    category: ProductCategory
    storage: StorageRequirement
    unit: Unit
    quantity: Decimal
    expiry_date: date
    pickup_from: datetime
    pickup_until: datetime
    notes: str | None


class CollectionResponse(ResponseModel):
    """The charity holding a listing, as shown to the business."""

    charity_name: str
    address: str
    city: str
    scheduled_at: datetime | None
    collector_name: str | None


class DonationResponse(FoodResponse):
    batch_id: int
    status: DonationStatus
    created_at: datetime
    history: list[StatusChangeResponse]
    collection: CollectionResponse | None
    # Accepted, but the pickup window ended without a confirmed collection.
    overdue: bool


class ClaimResponse(FoodResponse):
    """A listing as seen by a charity that has accepted it, now or in the past."""

    request_status: RequestStatus
    status: DonationStatus | None  # None once the charity no longer holds it
    business_name: str
    city: str
    address: str | None  # only while the charity holds it
    scheduled_at: datetime | None
    collector_name: str | None
    first_collection_from: datetime | None
    overdue: bool
    closing_note: str | None
    reported: bool  # by this charity


class SuggestedTime(ResponseModel):
    at: datetime
    reason: str


class SuggestedTimesResponse(ResponseModel):
    suggestions: list[SuggestedTime]
    note: str | None  # why there are none


class MatchResponse(ResponseModel):
    """Why a listing and a charity fit, and when collection could first happen."""

    reasons: list[str]
    first_collection_from: datetime
    first_collection_until: datetime
    distance_km: float | None  # straight line; None unless both locations are saved


class UnmatchedResponse(ResponseModel):
    """How many did not fit, and why. One of them can have several reasons."""

    not_matched_count: int
    not_matched: dict[Blocker, int]


class AvailableDonationResponse(FoodResponse):
    # The street address is shared only once a donation has been accepted.
    business_name: str
    city: str
    match: MatchResponse
    reported: bool  # by this charity


class AvailableDonationsResponse(UnmatchedResponse):
    listings: list[AvailableDonationResponse]


class ScorePartResponse(ResponseModel):
    label: str
    points: int
    maximum: int


class CharityMatchResponse(MatchResponse):
    charity_id: int
    charity_name: str
    city: str
    score: int
    score_parts: list[ScorePartResponse]


class ListingMatchesResponse(UnmatchedResponse):
    matches: list[CharityMatchResponse]
