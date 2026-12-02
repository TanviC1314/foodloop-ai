"""What became of donation listings, for one business or for the whole platform.

Every figure describes one set of listings: those *created* in the chosen period. Mixing
events by their own dates would let a rate compare this month's collections with last
month's listings.
"""

from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from statistics import median

from sqlalchemy import and_, select
from sqlalchemy.orm import Session, selectinload

from app.core import clock
from app.models.business import Business
from app.models.donation import (
    DonationListing,
    DonationRequest,
    DonationStatus,
    DonationStatusHistory,
    RequestStatus,
)
from app.models.inventory import InventoryBatch, Unit
from app.schemas.analytics import (
    CharityActivity,
    DonationAnalytics,
    Group,
    Outcomes,
    ProductGroup,
)
from app.schemas.dashboard import UnitTotal
from app.services import collection_service

SETTLED = ("collected", "unclaimed", "fell_through")
# How long charities had to claim a listing: from listing it to the end of its pickup window.
WINDOWS = (
    ("Under 4 hours", timedelta(hours=4)),
    ("4 to 24 hours", timedelta(hours=24)),
    ("Over 24 hours", None),
)


def for_business(db: Session, business: Business, days: int | None) -> DonationAnalytics:
    listings = _listings(db, days, DonationListing.business_id == business.id)
    return _analyse(listings, days, by_product=_by_product(listings))


def for_platform(db: Session, days: int | None) -> DonationAnalytics:
    listings = _listings(db, days)
    return _analyse(listings, days, by_city=_grouped(listings, _city))


def outcome(listing: DonationListing) -> str:
    if listing.status in (DonationStatus.COLLECTED, DonationStatus.COMPLETED):
        return "collected"
    if listing.status == DonationStatus.EXPIRED:
        return "fell_through" if listing.requests else "unclaimed"
    if listing.status == DonationStatus.CANCELLED:
        return "cancelled"
    return "held" if listing.status in collection_service.HELD else "waiting"


def _since(days: int | None) -> date | None:
    """The first day of a period of `days` calendar days that ends today."""
    return None if days is None else clock.today() - timedelta(days=days - 1)


def _listings(db: Session, days: int | None, *conditions) -> list[DonationListing]:
    query = (
        select(DonationListing)
        .where(*conditions)
        .order_by(DonationListing.id)
        .options(
            selectinload(DonationListing.history),
            selectinload(DonationListing.requests).selectinload(DonationRequest.charity),
            selectinload(DonationListing.batch).selectinload(InventoryBatch.product),
            selectinload(DonationListing.business),
        )
    )
    since = _since(days)
    if since is not None:
        # Midnight at the start of that day where the shop is.
        start = datetime.combine(since, time.min, tzinfo=clock.zone()).astimezone(UTC)
        query = query.where(
            DonationListing.history.any(
                and_(
                    DonationStatusHistory.from_status.is_(None),
                    DonationStatusHistory.created_at >= start,
                )
            )
        )
    return list(db.scalars(query))


def _analyse(
    listings: list[DonationListing],
    days: int | None,
    *,
    by_product: list[ProductGroup] | None = None,
    by_city: list[Group] | None = None,
) -> DonationAnalytics:
    outcomes = Counter(outcome(listing) for listing in listings)
    settled = sum(outcomes[name] for name in SETTLED)
    collected = [listing for listing in listings if outcome(listing) == "collected"]
    to_accept, to_collect, accepted = [], [], 0
    for listing in listings:
        acceptances = _times(listing, DonationStatus.ACCEPTED)
        if not acceptances:
            continue
        accepted += 1
        to_accept.append(acceptances[0] - _listed_at(listing))
        collections = _times(listing, DonationStatus.COLLECTED)
        if collections:
            to_collect.append(collections[0] - acceptances[-1])

    value = sum(
        (listing.quantity * listing.batch.product.unit_price for listing in collected), Decimal(0)
    )
    return DonationAnalytics(
        as_of=clock.today(),
        since=_since(days),
        listed=len(listings),
        outcomes=Outcomes(**{name: outcomes[name] for name in Outcomes.model_fields}),
        settled=settled,
        collection_rate=outcomes["collected"] / settled if settled else None,
        rescued=_totals((item.batch.product.unit, item.quantity) for item in collected),
        rescued_value=value.quantize(Decimal("0.01"), ROUND_HALF_UP),
        accepted=accepted,
        median_hours_to_accept=_median_hours(to_accept),
        median_hours_to_collect=_median_hours(to_collect),
        withdrawals=sum(
            request.status == RequestStatus.WITHDRAWN
            for listing in listings
            for request in listing.requests
        ),
        by_window=_by_window(listings),
        by_category=_grouped(listings, lambda item: item.batch.product.category.value),
        by_charity=_by_charity(listings),
        by_product=by_product,
        by_city=by_city,
    )


def _listed_at(listing: DonationListing) -> datetime:
    return listing.history[0].created_at


def _times(listing: DonationListing, status: DonationStatus) -> list[datetime]:
    """When the listing entered `status`, oldest first."""
    return [change.created_at for change in listing.history if change.to_status == status]


def _median_hours(durations: list[timedelta]) -> float | None:
    if not durations:
        return None
    # Two decimals, so that short waits can still be shown to within a minute.
    return round(median(d.total_seconds() for d in durations) / 3600, 2)


def _counts(name: str, listings: list[DonationListing]) -> dict:
    outcomes = Counter(outcome(listing) for listing in listings)
    return {
        "name": name,
        "listed": len(listings),
        "settled": sum(outcomes[key] for key in SETTLED),
        "collected": outcomes["collected"],
    }


def _grouped(listings: list[DonationListing], key: Callable[[DonationListing], str]) -> list[Group]:
    """One row per distinct key, the most listed first."""
    groups: dict[str, list[DonationListing]] = defaultdict(list)
    for listing in listings:
        groups[key(listing)].append(listing)
    rows = [Group(**_counts(name, members)) for name, members in groups.items()]
    return sorted(rows, key=lambda row: (-row.listed, row.name))


def _city(listing: DonationListing) -> str:
    # Cities are typed by hand: "leeds " and "Leeds" are one place.
    return listing.business.city.strip().title()


def _by_window(listings: list[DonationListing]) -> list[Group]:
    """Shortest first, including bands nothing falls in."""
    bands: list[list[DonationListing]] = [[] for _ in WINDOWS]
    for listing in listings:
        length = listing.pickup_until - _listed_at(listing)
        index = 0 if length < WINDOWS[0][1] else 1 if length <= WINDOWS[1][1] else 2
        bands[index].append(listing)
    return [
        Group(**_counts(name, members)) for (name, _), members in zip(WINDOWS, bands, strict=True)
    ]


def _by_product(listings: list[DonationListing]) -> list[ProductGroup]:
    groups: dict[int, list[DonationListing]] = defaultdict(list)
    for listing in listings:
        groups[listing.batch.product_id].append(listing)
    rows = []
    for members in groups.values():
        product = members[0].batch.product
        rows.append(
            ProductGroup(
                **_counts(product.name, members),
                unit=product.unit,
                quantity_collected=sum(
                    (item.quantity for item in members if outcome(item) == "collected"),
                    Decimal(0),
                ),
            )
        )
    return sorted(rows, key=lambda row: (-row.listed, row.name))


def _by_charity(listings: list[DonationListing]) -> list[CharityActivity]:
    names: dict[int, str] = {}
    tally: dict[int, Counter[str]] = defaultdict(Counter)
    for listing in listings:
        for request in listing.requests:
            if request.status == RequestStatus.WITHDRAWN:
                kind = "withdrawn"
            elif request.status == RequestStatus.ACTIVE and outcome(listing) in (
                "collected",
                "held",
            ):
                kind = outcome(listing)
            else:
                continue  # the shop cancelled, which says nothing about the charity
            names[request.charity_id] = request.charity.name
            tally[request.charity_id][kind] += 1
    rows = [
        CharityActivity(
            name=names[charity_id],
            collected=counts["collected"],
            held=counts["held"],
            withdrawn=counts["withdrawn"],
        )
        for charity_id, counts in tally.items()
    ]
    return sorted(rows, key=lambda row: (-row.collected, row.name))


def _totals(amounts: Iterable[tuple[Unit, Decimal]]) -> list[UnitTotal]:
    """Quantities summed per unit; different units are never added together."""
    totals: dict[Unit, Decimal] = defaultdict(Decimal)
    for unit, quantity in amounts:
        totals[unit] += quantity
    return [UnitTotal(unit=unit, quantity=totals[unit]) for unit in Unit if unit in totals]
