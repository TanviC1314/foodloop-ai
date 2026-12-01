"""Bridge between stored records and the pure matching rules in `matching.py`."""

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core import clock
from app.models.charity import Charity, VerificationStatus
from app.models.donation import DonationListing
from app.models.user import User
from app.services.matching import Match, Offer, Partner, Point, assess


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


def assess_pair(listing: DonationListing, charity: Charity) -> Match:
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
    return assess(offer, partner, clock.now(), clock.zone())


def _point(latitude: float | None, longitude: float | None) -> Point | None:
    if latitude is None or longitude is None:
        return None
    return Point(latitude, longitude)
