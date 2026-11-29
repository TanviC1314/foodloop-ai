"""Bridge between stored records and the pure matching rules in `matching.py`."""

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core import clock
from app.models.charity import Charity
from app.models.donation import DonationListing
from app.models.user import User
from app.services.matching import Match, Offer, Partner, assess


def active_charities(db: Session) -> list[Charity]:
    """Charities whose accounts are in use, in name order."""
    query = (
        select(Charity)
        .join(User, User.id == Charity.user_id)
        .where(User.is_active)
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
    )
    partner = Partner(
        city=charity.city,
        categories=frozenset(charity.accepted_categories),
        has_refrigeration=charity.has_refrigeration,
        has_freezer=charity.has_freezer,
        collect_from=charity.collect_from,
        collect_until=charity.collect_until,
        max_collections_per_day=charity.max_collections_per_day,
    )
    return assess(offer, partner, clock.now(), clock.zone())
