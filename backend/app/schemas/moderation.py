from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import StringConstraints

from app.models.business import BusinessType
from app.models.donation import DonationStatus
from app.models.inventory import Unit
from app.models.report import ReportReason, ReportStatus
from app.models.user import UserRole
from app.schemas.common import LongText, RequestModel, ResponseModel
from app.schemas.donation import StatusChangeResponse

Details = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class ReportRequest(RequestModel):
    reason: ReportReason
    details: Details


class ReportReceipt(ResponseModel):
    """What the charity that reported is told."""

    id: int
    reason: ReportReason
    status: ReportStatus
    created_at: datetime


class ReasonRequest(RequestModel):
    reason: LongText


class AccountResponse(ResponseModel):
    id: int
    full_name: str
    email: str
    role: UserRole
    active: bool
    registered_at: datetime
    organisation: str | None
    is_self: bool


class AccountPage(ResponseModel):
    total: int
    items: list[AccountResponse]


class AdminBusinessResponse(ResponseModel):
    id: int
    name: str
    business_type: BusinessType
    address: str
    city: str
    owner_id: int
    owner_name: str
    owner_email: str
    active: bool  # the owner's account
    registered_at: datetime
    listings: int
    open_listings: int
    collected: int
    open_reports: int


class BusinessPage(ResponseModel):
    total: int
    items: list[AdminBusinessResponse]


class AdminListingResponse(ResponseModel):
    id: int
    business_id: int
    business_name: str
    city: str
    product_name: str
    unit: Unit
    quantity: Decimal
    status: DonationStatus
    created_at: datetime
    pickup_from: datetime
    pickup_until: datetime
    notes: str | None
    charity_name: str | None  # the one holding or having collected it
    overdue: bool
    open_reports: int
    removable: bool
    history: list[StatusChangeResponse]


class ListingPage(ResponseModel):
    total: int
    items: list[AdminListingResponse]


class AdminReportResponse(ResponseModel):
    id: int
    status: ReportStatus
    reason: ReportReason
    details: str
    created_at: datetime
    charity_name: str
    resolution_note: str | None
    resolved_at: datetime | None
    listing_id: int
    listing_status: DonationStatus
    product_name: str
    unit: Unit
    quantity: Decimal
    listing_notes: str | None
    business_name: str
    city: str
    removable: bool  # upholding would take the listing down


class SummaryResponse(ResponseModel):
    pending_charities: int
    open_reports: int


class RouteFailures(ResponseModel):
    route: str
    failures: int


class SystemResponse(ResponseModel):
    """What this server process has done since it started."""

    started_at: datetime
    requests: int
    by_status: dict[str, int]
    median_ms: float | None
    p95_ms: float | None
    failing_routes: list[RouteFailures]
    database_ms: float
