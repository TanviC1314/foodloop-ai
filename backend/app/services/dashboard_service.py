"""Figures for a business's dashboard, all computed from stored records."""

from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core import clock
from app.core.errors import NotFoundError
from app.models.business import Business
from app.models.donation import DonationListing, DonationStatus
from app.models.forecast import ForecastRun, ForecastStatus
from app.models.inventory import InventoryBatch, Unit
from app.schemas.dashboard import (
    AtRisk,
    DashboardResponse,
    DonationSummary,
    RiskBatch,
    Surplus,
    SurplusProduct,
    UnitTotal,
    WeeklyCount,
)
from app.services import collection_service, forecast_service, inventory_service
from app.services.expiry import ExpiryStatus, days_to_expiry, expiry_status

WEEKS_SHOWN = 8
RESCUED = (DonationStatus.COLLECTED, DonationStatus.COMPLETED)


def build_dashboard(db: Session, business: Business) -> DashboardResponse:
    today = clock.today()
    batches = inventory_service.list_batches(db, business)
    listings = list(
        db.scalars(
            select(DonationListing)
            .where(DonationListing.business_id == business.id)
            .options(
                selectinload(DonationListing.requests),
                selectinload(DonationListing.history),
                selectinload(DonationListing.batch).selectinload(InventoryBatch.product),
            )
        )
    )
    return DashboardResponse(
        as_of=today,
        at_risk=_at_risk(batches, today),
        surplus=_surplus(db, business, batches, today),
        donations=_donations(listings),
        weekly_collections=_weekly_collections(listings, today),
    )


def _at_risk(batches: list[InventoryBatch], today: date) -> AtRisk:
    risky = [
        RiskBatch(
            batch_id=batch.id,
            product_name=batch.product.name,
            unit=batch.product.unit,
            quantity=batch.quantity,
            expiry_date=batch.expiry_date,
            days_to_expiry=days_to_expiry(batch.expiry_date, today),
            expiry_status=status,
        )
        for batch in batches
        if (status := expiry_status(batch.expiry_date, today)) != ExpiryStatus.FRESH
    ]
    counts = Counter(batch.expiry_status for batch in risky)
    return AtRisk(
        expired=counts[ExpiryStatus.EXPIRED],
        expiring_soon=counts[ExpiryStatus.EXPIRING_SOON],
        batches=risky,
    )


def _surplus(
    db: Session, business: Business, batches: list[InventoryBatch], today: date
) -> Surplus | None:
    try:
        run = forecast_service.latest_run(db, business)
    except NotFoundError:
        return None

    products = [
        SurplusProduct(
            product_name=forecast.product.name,
            unit=forecast.product.unit,
            quantity=forecast.predicted_surplus,
            value=(forecast.predicted_surplus * forecast.product.unit_price).quantize(
                Decimal("0.01"), ROUND_HALF_UP
            ),
        )
        for forecast in run.forecasts
        if forecast.predicted_surplus
    ]
    products.sort(key=lambda item: (-item.value, item.product_name))
    return Surplus(
        forecast_at=run.created_at,
        horizon_days=run.horizon_days,
        outdated=run.as_of < today or _stock_changed(run, batches),
        total_value=sum((item.value for item in products), Decimal("0.00")),
        totals=_totals((item.unit, item.quantity) for item in products),
        products=products,
        unknown_products=sum(
            forecast.status == ForecastStatus.INSUFFICIENT_HISTORY and forecast.stock_quantity > 0
            for forecast in run.forecasts
        ),
    )


def _stock_changed(run: ForecastRun, batches: list[InventoryBatch]) -> bool:
    """Whether the shelf differs from what the forecast looked at."""
    then = {(b.batch_id, b.quantity) for forecast in run.forecasts for b in forecast.batches}
    return then != {(batch.id, batch.quantity) for batch in batches}


def _donations(listings: list[DonationListing]) -> DonationSummary:
    by_status = Counter(listing.status for listing in listings)
    accepted = sum(bool(listing.requests) for listing in listings)
    # A listing the business withdrew before anyone accepted says nothing about charities.
    ignored = sum(
        listing.status == DonationStatus.EXPIRED and not listing.requests for listing in listings
    )
    decided = accepted + ignored
    return DonationSummary(
        open=by_status[DonationStatus.AVAILABLE],
        held=sum(by_status[status] for status in collection_service.HELD),
        collected=by_status[DonationStatus.COLLECTED],
        completed=by_status[DonationStatus.COMPLETED],
        overdue=sum(collection_service.is_overdue(listing) for listing in listings),
        rescued=_totals(
            (listing.batch.product.unit, listing.quantity)
            for listing in listings
            if listing.status in RESCUED
        ),
        accepted=accepted,
        decided=decided,
        acceptance_rate=accepted / decided if decided else None,
    )


def _weekly_collections(listings: list[DonationListing], today: date) -> list[WeeklyCount]:
    """Donations collected in each of the last weeks, including weeks with none."""
    this_week = today - timedelta(days=today.weekday())
    weeks = [this_week - timedelta(weeks=offset) for offset in reversed(range(WEEKS_SHOWN))]
    counts: Counter[date] = Counter()
    for listing in listings:
        for change in listing.history:
            if change.to_status == DonationStatus.COLLECTED:
                day = clock.local_date(change.created_at)
                counts[day - timedelta(days=day.weekday())] += 1
    return [WeeklyCount(week_start=week, donations=counts[week]) for week in weeks]


def _totals(amounts: Iterable[tuple[Unit, Decimal]]) -> list[UnitTotal]:
    totals: dict[Unit, Decimal] = defaultdict(Decimal)
    for unit, quantity in amounts:
        totals[unit] += quantity
    return [UnitTotal(unit=unit, quantity=totals[unit]) for unit in Unit if unit in totals]
