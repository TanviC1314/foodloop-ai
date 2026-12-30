"""Administrator screens for accounts, businesses, donation records and reports."""

import time
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import text

from app.api.deps import CurrentAdmin, DbSession
from app.core.metrics import metrics
from app.models.donation import ACTIVE_STATUSES, DonationListing, DonationStatus, RequestStatus
from app.models.report import ListingReport, ReportStatus
from app.models.user import User, UserRole
from app.schemas.donation import StatusChangeResponse
from app.schemas.moderation import (
    AccountPage,
    AccountResponse,
    AdminBusinessResponse,
    AdminListingResponse,
    AdminReportResponse,
    BusinessPage,
    ListingPage,
    ReasonRequest,
    SummaryResponse,
    SystemResponse,
)
from app.services import admin_service, collection_service, moderation_service
from app.services.admin_service import Account

router = APIRouter(prefix="/admin", tags=["admin"])

Search = Annotated[str | None, Query(max_length=120)]
Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0)]


def _account(account: Account, admin: User) -> AccountResponse:
    user = account.user
    return AccountResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=user.role,
        active=user.is_active,
        registered_at=user.created_at,
        organisation=account.organisation,
        is_self=user.id == admin.id,
    )


@router.get("/summary", response_model=SummaryResponse)
def summary(db: DbSession, admin: CurrentAdmin) -> SummaryResponse:
    pending, reports = admin_service.waiting(db)
    return SummaryResponse(pending_charities=pending, open_reports=reports)


@router.get("/system", response_model=SystemResponse)
def system_status(db: DbSession, admin: CurrentAdmin) -> SystemResponse:
    """Traffic, failures and timings, counted in memory by this process."""
    started = time.perf_counter()
    db.execute(text("SELECT 1"))
    database_ms = round((time.perf_counter() - started) * 1000, 1)
    return SystemResponse(**metrics.snapshot(), database_ms=database_ms)


@router.get("/users", response_model=AccountPage)
def list_users(
    db: DbSession,
    admin: CurrentAdmin,
    role: UserRole | None = None,
    q: Search = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> AccountPage:
    total, accounts = admin_service.list_accounts(db, role, q, limit, offset)
    return AccountPage(total=total, items=[_account(a, admin) for a in accounts])


@router.post("/users/{user_id}/suspend", response_model=AccountResponse)
def suspend_user(
    user_id: int, data: ReasonRequest, db: DbSession, admin: CurrentAdmin
) -> AccountResponse:
    """Block sign-in, and cancel the account's listings or free its accepted donations."""
    user = moderation_service.suspend(db, admin, user_id, data.reason)
    return _account(admin_service.account(db, user), admin)


@router.post("/users/{user_id}/restore", response_model=AccountResponse)
def restore_user(user_id: int, db: DbSession, admin: CurrentAdmin) -> AccountResponse:
    user = moderation_service.restore(db, admin, user_id)
    return _account(admin_service.account(db, user), admin)


@router.get("/businesses", response_model=BusinessPage)
def list_businesses(
    db: DbSession,
    admin: CurrentAdmin,
    q: Search = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> BusinessPage:
    total, cases = admin_service.list_businesses(db, q, limit, offset)
    return BusinessPage(
        total=total,
        items=[
            AdminBusinessResponse(
                id=case.business.id,
                name=case.business.name,
                business_type=case.business.business_type,
                address=case.business.address,
                city=case.business.city,
                owner_id=case.owner.id,
                owner_name=case.owner.full_name,
                owner_email=case.owner.email,
                active=case.owner.is_active,
                registered_at=case.business.created_at,
                listings=case.listings,
                open_listings=case.open_listings,
                collected=case.collected,
                open_reports=case.open_reports,
            )
            for case in cases
        ],
    )


def _actor(listing: DonationListing, user: User | None) -> str | None:
    if user is None:
        return None
    for claim in listing.requests:
        if claim.charity.user_id == user.id:
            return claim.charity.name
    return user.full_name


def _listing(listing: DonationListing, open_reports: int) -> AdminListingResponse:
    holder = next((r for r in reversed(listing.requests) if r.status == RequestStatus.ACTIVE), None)
    product = listing.batch.product
    return AdminListingResponse(
        id=listing.id,
        business_id=listing.business_id,
        business_name=listing.business.name,
        city=listing.business.city,
        product_name=product.name,
        unit=product.unit,
        quantity=listing.quantity,
        status=listing.status,
        created_at=listing.created_at,
        pickup_from=listing.pickup_from,
        pickup_until=listing.pickup_until,
        notes=listing.notes,
        charity_name=holder.charity.name if holder else None,
        overdue=collection_service.is_overdue(listing),
        open_reports=open_reports,
        removable=listing.status in ACTIVE_STATUSES,
        history=[
            StatusChangeResponse(
                from_status=change.from_status,
                to_status=change.to_status,
                changed_by=_actor(listing, change.user),
                note=change.note,
                created_at=change.created_at,
            )
            for change in listing.history
        ],
    )


@router.get("/donations", response_model=ListingPage)
def list_donations(
    db: DbSession,
    admin: CurrentAdmin,
    status: DonationStatus | None = None,
    business_id: int | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> ListingPage:
    """Every business's listings, newest first."""
    total, listings = admin_service.list_listings(db, status, business_id, limit, offset)
    reports = admin_service.open_report_counts(db, [item.id for item in listings])
    return ListingPage(
        total=total, items=[_listing(item, reports.get(item.id, 0)) for item in listings]
    )


@router.post("/donations/{listing_id}/remove", response_model=AdminListingResponse)
def remove_donation(
    listing_id: int, data: ReasonRequest, db: DbSession, admin: CurrentAdmin
) -> AdminListingResponse:
    """Take down a listing that has not been collected. Both sides are told why."""
    moderation_service.remove_listing(db, admin, listing_id, data.reason)
    return _listing(admin_service.get_listing(db, listing_id), 0)


def _report(report: ListingReport) -> AdminReportResponse:
    listing = report.listing
    product = listing.batch.product
    return AdminReportResponse(
        id=report.id,
        status=report.status,
        reason=report.reason,
        details=report.details,
        created_at=report.created_at,
        charity_name=report.charity.name,
        resolution_note=report.resolution_note,
        resolved_at=report.resolved_at,
        listing_id=listing.id,
        listing_status=listing.status,
        product_name=product.name,
        unit=product.unit,
        quantity=listing.quantity,
        listing_notes=listing.notes,
        business_name=listing.business.name,
        city=listing.business.city,
        removable=report.status == ReportStatus.OPEN and listing.status in ACTIVE_STATUSES,
    )


@router.get("/reports", response_model=list[AdminReportResponse])
def list_reports(
    db: DbSession,
    admin: CurrentAdmin,
    status: Annotated[ReportStatus | None, Query(description="All, if not given")] = None,
    limit: Limit = 100,
) -> list[AdminReportResponse]:
    return [_report(report) for report in admin_service.list_reports(db, status, limit)]


def _decided(db: DbSession, report_id: int) -> AdminReportResponse:
    [report] = admin_service.list_reports(db, None, 1, report_id=report_id)
    return _report(report)


@router.post("/reports/{report_id}/uphold", response_model=AdminReportResponse)
def uphold_report(
    report_id: int, data: ReasonRequest, db: DbSession, admin: CurrentAdmin
) -> AdminReportResponse:
    """Agree with a report, removing the listing if it has not been collected or closed."""
    moderation_service.uphold_report(db, admin, report_id, data.reason)
    return _decided(db, report_id)


@router.post("/reports/{report_id}/dismiss", response_model=AdminReportResponse)
def dismiss_report(
    report_id: int, data: ReasonRequest, db: DbSession, admin: CurrentAdmin
) -> AdminReportResponse:
    moderation_service.dismiss_report(db, admin, report_id, data.reason)
    return _decided(db, report_id)
