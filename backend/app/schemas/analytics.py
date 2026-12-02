from datetime import date
from decimal import Decimal

from app.models.inventory import Unit
from app.schemas.common import ResponseModel
from app.schemas.dashboard import UnitTotal


class Outcomes(ResponseModel):
    """Where the listings stand. Each listing is counted exactly once."""

    collected: int  # picked up, whether or not the shop has marked it complete
    unclaimed: int  # expired without any charity accepting
    fell_through: int  # expired after every charity that accepted had withdrawn
    cancelled: int  # taken back by the shop
    waiting: int  # open to charities now
    held: int  # accepted or scheduled, not yet collected


class Group(ResponseModel):
    name: str
    listed: int
    settled: int  # collected, unclaimed or fell through
    collected: int


class ProductGroup(Group):
    unit: Unit
    quantity_collected: Decimal


class CharityActivity(ResponseModel):
    name: str
    collected: int
    held: int
    withdrawn: int


class DonationAnalytics(ResponseModel):
    """About the listings created in the period, whatever happened to them afterwards."""

    as_of: date
    since: date | None  # None means all time
    listed: int
    outcomes: Outcomes
    settled: int
    collection_rate: float | None  # collected / settled; None when nothing has settled
    rescued: list[UnitTotal]
    rescued_value: Decimal  # at today's selling prices
    accepted: int  # listings accepted at least once
    median_hours_to_accept: float | None
    median_hours_to_collect: float | None  # from the successful acceptance
    withdrawals: int
    by_window: list[Group]
    by_category: list[Group]
    by_charity: list[CharityActivity]
    by_product: list[ProductGroup] | None = None  # a shop's own view only
    by_city: list[Group] | None = None  # the platform view only
