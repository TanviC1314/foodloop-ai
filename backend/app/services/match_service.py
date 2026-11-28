"""Apply the matching rules in `matching.py` to stored listings and charities.

Matches are worked out when asked for, so they always reflect the current profiles.
"""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Generic, TypeVar

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core import clock
from app.core.errors import ConflictError
from app.models.business import Business
from app.models.charity import Charity
from app.models.donation import DonationListing, DonationStatus
from app.models.user import User
from app.services import donation_service
from app.services.matching import Blocker, Match, Offer, Partner, assess

Candidate = TypeVar("Candidate")


@dataclass(frozen=True)
class Matches(Generic[Candidate]):
    """What fits, and counts of why the rest did not. One reject can have several reasons."""

    found: list[tuple[Candidate, Match]]
    not_matched_count: int
    not_matched: dict[Blocker, int]


def charities_for_listing(db: Session, business: Business, listing_id: int) -> Matches[Charity]:
    """Suitable charities for one of the business's open listings, best first."""
    listing = donation_service.get_listing(db, business, listing_id)
    if listing.status != DonationStatus.AVAILABLE:
        raise ConflictError(f"A listing that is {listing.status.value} has no matches")
    charities = db.scalars(
        select(Charity)
        .join(User, User.id == Charity.user_id)
        .where(User.is_active)
        .options(selectinload(Charity.categories))
        .order_by(Charity.name, Charity.id)
    )
    offer = _offer(listing)
    result = _collect((charity, _assess(offer, _partner(charity))) for charity in charities)
    result.found.sort(key=lambda pair: -pair[1].score)  # stable: ties stay in name order
    return result


def listings_for_charity(db: Session, charity: Charity) -> Matches[DonationListing]:
    """Open listings this charity can take, the most urgent first."""
    partner = _partner(charity)
    return _collect(
        (listing, _assess(_offer(listing), partner))
        for listing in donation_service.list_available(db)
    )


def assess_pair(listing: DonationListing, charity: Charity) -> Match:
    return _assess(_offer(listing), _partner(charity))


def _collect(assessed: Iterable[tuple[Candidate, Match]]) -> Matches[Candidate]:
    found = []
    reasons: Counter[Blocker] = Counter()
    rejected = 0
    for candidate, match in assessed:
        if match.eligible:
            found.append((candidate, match))
        else:
            rejected += 1
            reasons.update(match.blockers)
    return Matches(found, rejected, dict(reasons))


def _assess(offer: Offer, partner: Partner) -> Match:
    return assess(offer, partner, clock.now(), clock.zone())


def _offer(listing: DonationListing) -> Offer:
    product = listing.batch.product
    return Offer(
        category=product.category,
        storage=product.storage,
        city=listing.business.city,
        pickup_from=listing.pickup_from,
        pickup_until=listing.pickup_until,
    )


def _partner(charity: Charity) -> Partner:
    return Partner(
        city=charity.city,
        categories=frozenset(charity.accepted_categories),
        has_refrigeration=charity.has_refrigeration,
        has_freezer=charity.has_freezer,
        collect_from=charity.collect_from,
        collect_until=charity.collect_until,
        max_collections_per_day=charity.max_collections_per_day,
    )
