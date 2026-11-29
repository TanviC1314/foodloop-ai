from datetime import date, datetime
from decimal import Decimal

from app.models.inventory import Unit
from app.schemas.common import ResponseModel
from app.services.expiry import ExpiryStatus


class UnitTotal(ResponseModel):
    """Quantities in different units are never added together."""

    unit: Unit
    quantity: Decimal


class RiskBatch(ResponseModel):
    batch_id: int
    product_name: str
    unit: Unit
    quantity: Decimal
    expiry_date: date
    days_to_expiry: int
    expiry_status: ExpiryStatus


class AtRisk(ResponseModel):
    expired: int
    expiring_soon: int
    batches: list[RiskBatch]


class SurplusProduct(ResponseModel):
    product_name: str
    unit: Unit
    quantity: Decimal
    value: Decimal  # at the current selling price


class Surplus(ResponseModel):
    """From the latest forecast run."""

    forecast_at: datetime
    horizon_days: int
    # The forecast is from an earlier day, or stock has changed since it ran.
    outdated: bool
    total_value: Decimal
    totals: list[UnitTotal]
    products: list[SurplusProduct]
    unknown_products: int  # stocked, but without enough history to forecast


class DonationSummary(ResponseModel):
    open: int  # waiting for a charity
    held: int  # accepted or scheduled
    collected: int  # picked up, not yet completed
    completed: int
    overdue: int
    rescued: list[UnitTotal]  # collected and completed
    accepted: int  # listings a charity has accepted at least once
    decided: int  # those, plus listings that expired with nobody accepting
    acceptance_rate: float | None  # None until something has been decided


class WeeklyCount(ResponseModel):
    week_start: date  # a Monday
    donations: int


class DashboardResponse(ResponseModel):
    as_of: date
    at_risk: AtRisk
    surplus: Surplus | None  # None until a forecast has been run
    donations: DonationSummary
    weekly_collections: list[WeeklyCount]
