"""Accepting, scheduling and collecting donations.

    available -> accepted -> collection scheduled -> collected -> completed

The charity accepts, schedules and may withdraw. Either side can confirm collection; the
business then completes the donation. Only `available` listings expire automatically: once a
charity holds one, the software cannot know whether the food has left the premises.

Every change locks the listing first, so two people cannot act on it at once.
"""

from datetime import datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core import clock
from app.core.errors import BusinessRuleError, ConflictError, NotFoundError
from app.models.business import Business
from app.models.charity import Charity
from app.models.donation import (
    CollectionSchedule,
    DonationListing,
    DonationRequest,
    DonationStatus,
    RequestStatus,
)
from app.models.inventory import InventoryBatch
from app.models.user import User
from app.schemas.donation import ScheduleRequest
from app.services import (
    auth_service,
    charity_service,
    collection_times,
    donation_service,
    notification_service,
    pairing,
)
from app.services.matching import Blocker, collection_slots

# A time picked "now" is slightly in the past by the time it arrives.
CLOCK_TOLERANCE = timedelta(minutes=5)

HELD = (DonationStatus.ACCEPTED, DonationStatus.COLLECTION_SCHEDULED)
_BOOKED = (
    DonationStatus.COLLECTION_SCHEDULED,
    DonationStatus.COLLECTED,
    DonationStatus.COMPLETED,
)
_MISMATCH = {
    Blocker.CITY: "it is in another city",
    Blocker.DISTANCE: "it is further than you can travel",
    Blocker.CATEGORY: "you do not accept this kind of food",
    Blocker.STORAGE: "you cannot store it",
    Blocker.HOURS: "its pickup window is outside your collection hours",
    Blocker.BOOKED: "you are at your daily limit whenever it could be collected",
}


def is_overdue(listing: DonationListing) -> bool:
    return listing.status in HELD and listing.pickup_until <= clock.now()


def accept(db: Session, charity: Charity, user: User, listing_id: int) -> DonationRequest:
    auth_service.require_active(db, user.id)
    charity_service.require_verified(charity)
    listing = donation_service.lock_listing(db, listing_id)
    if listing is None:
        raise NotFoundError("Donation not found")
    if listing.status != DonationStatus.AVAILABLE or listing.pickup_until <= clock.now():
        raise ConflictError("This donation is no longer available")
    match = pairing.assess_pair(listing, charity, pairing.history_of(db, charity))
    if not match.eligible:
        raise _does_not_fit(match.blockers)

    db.add(
        DonationRequest(
            listing_id=listing.id,
            charity_id=charity.id,
            requested_by=user.id,
            status=RequestStatus.ACTIVE,
            match_score=match.score,
        )
    )
    donation_service.record_status(db, listing, DonationStatus.ACCEPTED, user.id)
    notification_service.accepted(db, listing, charity)
    db.commit()
    return get_claim(db, charity, listing_id)


def schedule(
    db: Session, charity: Charity, user: User, listing_id: int, data: ScheduleRequest
) -> DonationRequest:
    """Set or change the collection time."""
    listing, claim = _held_claim(db, charity, listing_id)
    # The profile may have changed since accepting, so what the charity can handle is
    # checked again. Where it is was settled on accepting: a location added or corrected
    # since then must not strand a donation it holds. Hours are checked precisely below.
    handling = (Blocker.CATEGORY, Blocker.STORAGE)
    blockers = [b for b in pairing.assess_pair(listing, charity).blockers if b in handling]
    if blockers:
        raise _does_not_fit(blockers)

    when = data.scheduled_at
    if when < clock.now() - CLOCK_TOLERANCE:
        raise BusinessRuleError("The collection time is in the past")
    if not listing.pickup_from - CLOCK_TOLERANCE <= when <= listing.pickup_until:
        raise BusinessRuleError("Choose a time inside the pickup window")
    local = when.astimezone(clock.zone())
    if not charity.collect_from <= local.time() <= charity.collect_until:
        raise BusinessRuleError("That time is outside your collection hours")
    _check_capacity(db, charity, claim, local.date())

    changed = claim.schedule is not None
    if not changed:
        claim.schedule = CollectionSchedule(scheduled_at=when, collector_name=data.collector_name)
    else:
        claim.schedule.scheduled_at = when
        claim.schedule.collector_name = data.collector_name
    # Someone who has just booked a time this close does not need reminding of it.
    booked_late = when - clock.now() <= notification_service.REMINDER_LEAD
    claim.schedule.reminder_sent_at = clock.now() if booked_late else None
    notification_service.scheduled(db, listing, charity, when, data.collector_name, changed=changed)
    donation_service.record_status(
        db,
        listing,
        DonationStatus.COLLECTION_SCHEDULED,
        user.id,
        f"{local:%d %b %H:%M}, collector {data.collector_name}",
    )
    db.commit()
    return get_claim(db, charity, listing_id)


def withdraw(
    db: Session, charity: Charity, user: User, listing_id: int, reason: str | None
) -> DonationRequest:
    """Give a donation up so that someone else can take it, if there is still time."""
    listing, claim = _held_claim(db, charity, listing_id)
    claim.status = RequestStatus.WITHDRAWN
    claim.closing_note = reason or None
    note = f"Withdrawn: {reason}" if reason else "Withdrawn by the charity"
    reopened = listing.pickup_until > clock.now()
    if reopened:
        donation_service.record_status(db, listing, DonationStatus.AVAILABLE, user.id, note)
        notification_service.listing_opened(db, listing, withdrawn_by=charity)
    else:
        donation_service.release(db, listing, DonationStatus.EXPIRED, user.id, note)
    notification_service.withdrawn(db, listing, charity, reason, reopened=reopened)
    db.commit()
    return get_claim(db, charity, listing_id)


def confirm_collection(
    db: Session, charity: Charity, user: User, listing_id: int
) -> DonationRequest:
    listing, _ = _held_claim(db, charity, listing_id)
    _collect(db, listing, user)
    return get_claim(db, charity, listing_id)


def mark_collected(db: Session, business: Business, user: User, listing_id: int) -> DonationListing:
    listing = donation_service.lock_own_listing(db, business, listing_id)
    _collect(db, listing, user)
    return donation_service.get_listing(db, business, listing_id)


def complete(db: Session, business: Business, user: User, listing_id: int) -> DonationListing:
    listing = donation_service.lock_own_listing(db, business, listing_id)
    if listing.status != DonationStatus.COLLECTED:
        raise ConflictError("Only a collected donation can be completed")
    donation_service.record_status(db, listing, DonationStatus.COMPLETED, user.id)
    db.commit()
    return donation_service.get_listing(db, business, listing_id)


def list_claims(db: Session, charity: Charity, limit: int = 100) -> list[DonationRequest]:
    """The charity's current and past claims, newest first."""
    query = _claims_of(charity).order_by(DonationRequest.id.desc()).limit(limit)
    return list(db.scalars(query))


def get_claim(db: Session, charity: Charity, listing_id: int) -> DonationRequest:
    """The charity's most recent claim on a listing."""
    query = (
        _claims_of(charity)
        .where(DonationRequest.listing_id == listing_id)
        .order_by(DonationRequest.id.desc())
        .limit(1)
        .execution_options(populate_existing=True)
    )
    claim = db.scalar(query)
    if claim is None:
        raise NotFoundError("Donation not found")
    return claim


def _claims_of(charity: Charity):
    listing = selectinload(DonationRequest.listing)
    return (
        select(DonationRequest)
        .where(DonationRequest.charity_id == charity.id)
        .options(
            selectinload(DonationRequest.schedule),
            listing.selectinload(DonationListing.business),
            listing.selectinload(DonationListing.batch).selectinload(InventoryBatch.product),
        )
    )


def _held_claim(
    db: Session, charity: Charity, listing_id: int
) -> tuple[DonationListing, DonationRequest]:
    """Lock a listing this charity currently holds and has not yet collected."""
    listing = donation_service.lock_listing(db, listing_id)
    claim = listing.active_request if listing else None
    if claim is None or claim.charity_id != charity.id:
        # Covers never claimed and no longer held, without saying who holds it now.
        raise NotFoundError("You do not currently hold this donation")
    if listing.status not in HELD:
        raise ConflictError("This donation has already been collected")
    return listing, claim


def _collect(db: Session, listing: DonationListing, user: User) -> None:
    if listing.status != DonationStatus.COLLECTION_SCHEDULED:
        raise ConflictError("Only a scheduled collection can be confirmed")
    if clock.now() < listing.pickup_from - CLOCK_TOLERANCE:
        raise BusinessRuleError("The pickup window has not started yet")
    donation_service.record_status(db, listing, DonationStatus.COLLECTED, user.id)
    db.commit()


def suggested_times(db: Session, charity: Charity, listing_id: int) -> collection_times.Advice:
    """When the charity might collect something it holds."""
    claim = get_claim(db, charity, listing_id)
    listing = claim.listing
    if claim.status != RequestStatus.ACTIVE or listing.status not in HELD:
        raise ConflictError("This donation is no longer waiting to be collected")
    others = db.execute(
        select(CollectionSchedule.scheduled_at, DonationListing.business_id)
        .join(DonationRequest, DonationRequest.id == CollectionSchedule.request_id)
        .join(DonationListing, DonationListing.id == DonationRequest.listing_id)
        .where(
            DonationRequest.charity_id == charity.id,
            DonationRequest.status == RequestStatus.ACTIVE,
            DonationRequest.id != claim.id,
            DonationListing.status.in_(_BOOKED),
            CollectionSchedule.scheduled_at >= clock.now() - timedelta(days=1),
        )
    ).all()
    slots = collection_slots(
        max(listing.pickup_from, clock.now()),
        listing.pickup_until,
        charity.collect_from,
        charity.collect_until,
        clock.zone(),
    )
    bookings = [
        collection_times.Booking(at, business_id == listing.business_id)
        for at, business_id in others
    ]
    return collection_times.suggest(
        slots, clock.now(), bookings, charity.max_collections_per_day, clock.zone()
    )


def _check_capacity(db: Session, charity: Charity, claim: DonationRequest, day) -> None:
    # Serialise scheduling per charity so that two requests cannot both take the last place.
    db.execute(select(Charity.id).where(Charity.id == charity.id).with_for_update(key_share=True))
    zone = clock.zone()
    start = datetime.combine(day, time.min, zone)
    end = datetime.combine(day + timedelta(days=1), time.min, zone)
    booked = db.scalar(
        select(func.count())
        .select_from(CollectionSchedule)
        .join(DonationRequest, DonationRequest.id == CollectionSchedule.request_id)
        .join(DonationListing, DonationListing.id == DonationRequest.listing_id)
        .where(
            DonationRequest.charity_id == charity.id,
            DonationRequest.status == RequestStatus.ACTIVE,
            DonationRequest.id != claim.id,
            DonationListing.status.in_(_BOOKED),
            CollectionSchedule.scheduled_at >= start,
            CollectionSchedule.scheduled_at < end,
        )
    )
    if booked >= charity.max_collections_per_day:
        raise ConflictError(f"You already have {booked} collections on that day, your daily limit")


def _does_not_fit(blockers) -> BusinessRuleError:
    reasons = ", ".join(_MISMATCH[blocker] for blocker in blockers)
    return BusinessRuleError(f"This donation does not fit your profile: {reasons}")
