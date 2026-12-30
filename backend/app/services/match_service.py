"""Apply the matching rules in `matching.py` to stored listings and charities.

Matches are worked out when asked for, so they always reflect the current profiles.
"""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Generic, TypeVar

from sqlalchemy.orm import Session

from app.core.errors import ConflictError
from app.models.business import Business
from app.models.charity import Charity
from app.models.donation import DonationListing, DonationStatus
from app.services import donation_service, pairing
from app.services.matching import Blocker, Match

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
    charities = pairing.active_charities(db)
    histories = pairing.histories(db, charities)
    result = _collect(
        (charity, pairing.assess_pair(listing, charity, histories[charity.id]))
        for charity in charities
    )
    result.found.sort(key=lambda pair: -pair[1].score)  # stable: ties stay in name order
    return result


def listings_for_charity(db: Session, charity: Charity) -> Matches[DonationListing]:
    """Open listings this charity can take, the most urgent first."""
    history = pairing.history_of(db, charity)
    return _collect(
        (listing, pairing.assess_pair(listing, charity, history))
        for listing in donation_service.list_available(db)
    )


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
