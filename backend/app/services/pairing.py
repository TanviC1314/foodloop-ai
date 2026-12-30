"""Bridge between stored records and the pure matching rules in `matching.py`."""

from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import UTC, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core import clock
from app.models.charity import Charity, VerificationStatus
from app.models.donation import (
    CollectionSchedule,
    DonationListing,
    DonationRequest,
    DonationStatus,
    RequestStatus,
)
from app.models.user import User
from app.services.matching import NO_HISTORY, History, Match, Offer, Partner, Point, assess

SHARE_WINDOW = timedelta(days=30)
FOLLOW_THROUGH_WINDOW = timedelta(days=90)
_COLLECTED = (DonationStatus.COLLECTED, DonationStatus.COMPLETED)
_BOOKED = (DonationStatus.COLLECTION_SCHEDULED, *_COLLECTED)


def active_charities(db: Session) -> list[Charity]:
    """Verified charities whose accounts are in use, in name order."""
    query = (
        select(Charity)
        .join(User, User.id == Charity.user_id)
        .where(User.is_active, Charity.verification_status == VerificationStatus.VERIFIED)
        .options(selectinload(Charity.categories))
        .order_by(Charity.name, Charity.id)
    )
    return list(db.scalars(query))


def histories(db: Session, charities: Iterable[Charity]) -> dict[int, History]:
    """What each charity has booked, and how its recent claims went."""
    ids = [charity.id for charity in charities]
    now = clock.now()
    zone = clock.zone()

    booked: dict[int, Counter] = defaultdict(Counter)
    for charity_id, at in db.execute(
        select(DonationRequest.charity_id, CollectionSchedule.scheduled_at)
        .join(CollectionSchedule, CollectionSchedule.request_id == DonationRequest.id)
        .join(DonationListing, DonationListing.id == DonationRequest.listing_id)
        .where(
            DonationRequest.charity_id.in_(ids),
            DonationRequest.status == RequestStatus.ACTIVE,
            DonationListing.status.in_(_BOOKED),
            CollectionSchedule.scheduled_at >= now - timedelta(days=1),
        )
    ):
        booked[charity_id][at.astimezone(zone).date()] += 1

    recent: Counter[int] = Counter()
    collected: Counter[int] = Counter()
    withdrawn: Counter[int] = Counter()
    for charity_id, status, listing_status, created in db.execute(
        select(
            DonationRequest.charity_id,
            DonationRequest.status,
            DonationListing.status,
            DonationRequest.created_at,
        )
        .join(DonationListing, DonationListing.id == DonationRequest.listing_id)
        .where(
            DonationRequest.charity_id.in_(ids),
            DonationRequest.created_at >= now - FOLLOW_THROUGH_WINDOW,
        )
    ):
        if status == RequestStatus.WITHDRAWN:
            withdrawn[charity_id] += 1
        elif status == RequestStatus.ACTIVE:
            if listing_status in _COLLECTED:
                collected[charity_id] += 1
            # SQLite returns this server default without its offset.
            aware = created if created.tzinfo else created.replace(tzinfo=UTC)
            if aware >= now - SHARE_WINDOW:
                recent[charity_id] += 1

    return {i: History(dict(booked[i]), recent[i], collected[i], withdrawn[i]) for i in ids}


def history_of(db: Session, charity: Charity) -> History:
    return histories(db, [charity])[charity.id]


def assess_pair(listing: DonationListing, charity: Charity, history: History = NO_HISTORY) -> Match:
    product = listing.batch.product
    offer = Offer(
        category=product.category,
        storage=product.storage,
        city=listing.business.city,
        pickup_from=listing.pickup_from,
        pickup_until=listing.pickup_until,
        location=_point(listing.business.latitude, listing.business.longitude),
    )
    partner = Partner(
        city=charity.city,
        categories=frozenset(charity.accepted_categories),
        has_refrigeration=charity.has_refrigeration,
        has_freezer=charity.has_freezer,
        collect_from=charity.collect_from,
        collect_until=charity.collect_until,
        max_collections_per_day=charity.max_collections_per_day,
        location=_point(charity.latitude, charity.longitude),
        max_travel_km=charity.max_travel_km,
    )
    return assess(offer, partner, clock.now(), clock.zone(), history)


def _point(latitude: float | None, longitude: float | None) -> Point | None:
    if latitude is None or longitude is None:
        return None
    return Point(latitude, longitude)
