"""Reports, and what an administrator can do about an account or a listing.

Suspending an account takes effect at once: it cannot sign in, and what it has in progress is
dealt with in the same transaction. A shop's unfinished listings are cancelled. Donations a
charity has accepted and not collected are freed for someone else.

Locks are taken in one order everywhere: user rows, then listings, then stock batches.
"""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import (
    AuthenticationError,
    BusinessRuleError,
    ConflictError,
    NotFoundError,
)
from app.models.audit import AuditAction
from app.models.business import Business
from app.models.charity import Charity, VerificationStatus
from app.models.donation import (
    ACTIVE_STATUSES,
    DonationListing,
    DonationRequest,
    DonationStatus,
    RequestStatus,
)
from app.models.report import ListingReport, ReportReason, ReportStatus
from app.models.user import User, UserRole
from app.services import (
    audit_service,
    collection_service,
    donation_service,
    notification_service,
    pairing,
)

CHARITY_SUSPENDED = "Account suspended by an administrator"
SHOP_SUSPENDED = "The shop's account has been suspended"


def suspend(db: Session, admin: User, user_id: int, reason: str) -> User:
    user = _lock_account(db, admin, user_id)
    if not user.is_active:
        raise ConflictError("This account is already suspended")
    user.is_active = False
    db.flush()  # so that matching no longer offers this account anything
    if user.role == UserRole.OWNER:
        _cancel_listings_of(db, admin, user)
    elif user.role == UserRole.CHARITY:
        _free_claims_of(db, admin, user)
    audit_service.record(
        db,
        admin,
        AuditAction.USER_SUSPENDED,
        "user",
        user.id,
        f"Suspended {user.role} account {user.full_name}, {user.email}. Reason: {reason}",
    )
    db.commit()
    return user


def restore(db: Session, admin: User, user_id: int) -> User:
    """Let the account in again. Listings cancelled by the suspension stay cancelled."""
    user = _lock_account(db, admin, user_id)
    if user.is_active:
        raise ConflictError("This account is not suspended")
    user.is_active = True
    audit_service.record(
        db,
        admin,
        AuditAction.USER_RESTORED,
        "user",
        user.id,
        f"Restored {user.role} account {user.full_name}, {user.email}",
    )
    db.commit()
    return user


def _lock_account(db: Session, admin: User, user_id: int) -> User:
    if user_id == admin.id:
        raise BusinessRuleError("You cannot suspend or restore your own account")
    # Both rows, lowest id first, so two administrators suspending each other cannot both
    # succeed. NO KEY UPDATE still lets rows that merely refer to these users be inserted.
    locked = {
        user.id: user
        for user in db.scalars(
            select(User)
            .where(User.id.in_((admin.id, user_id)))
            .order_by(User.id)
            .with_for_update(key_share=True)
            .execution_options(populate_existing=True)
        )
    }
    if not locked[admin.id].is_active:
        raise AuthenticationError("Your account has been suspended")
    if user_id not in locked:
        raise NotFoundError("Account not found")
    return locked[user_id]


def _cancel_listings_of(db: Session, admin: User, owner: User) -> None:
    listings = db.scalars(
        select(DonationListing)
        .join(Business, Business.id == DonationListing.business_id)
        .where(Business.owner_id == owner.id, DonationListing.status.in_(ACTIVE_STATUSES))
        .order_by(DonationListing.batch_id, DonationListing.id)
        .with_for_update(of=DonationListing)
        .execution_options(populate_existing=True)
    ).all()
    for listing in listings:
        _take_down(db, admin, listing, SHOP_SUSPENDED)


def _free_claims_of(db: Session, admin: User, charity_user: User) -> None:
    charity = db.scalar(select(Charity).where(Charity.user_id == charity_user.id))
    if charity is None:
        return
    listings = db.scalars(
        select(DonationListing)
        .join(DonationRequest, DonationRequest.listing_id == DonationListing.id)
        .where(
            DonationRequest.charity_id == charity.id,
            DonationRequest.status == RequestStatus.ACTIVE,
            DonationListing.status.in_(collection_service.HELD),
        )
        .order_by(DonationListing.batch_id, DonationListing.id)
        .with_for_update(of=DonationListing)
        .execution_options(populate_existing=True)
    ).all()
    for listing in listings:
        claim = listing.active_request
        if claim.charity_id != charity.id:
            continue  # it changed hands while we waited for the lock
        claim.status = RequestStatus.CANCELLED
        claim.closing_note = CHARITY_SUSPENDED
        reopened = listing.pickup_until > clock.now()
        if reopened:
            donation_service.record_status(
                db, listing, DonationStatus.AVAILABLE, admin.id, CHARITY_SUSPENDED
            )
            notification_service.listing_opened(db, listing, withdrawn_by=charity)
        else:
            donation_service.release(
                db, listing, DonationStatus.EXPIRED, admin.id, CHARITY_SUSPENDED
            )
        notification_service.claim_removed(db, listing, charity, reopened=reopened)


def remove_listing(db: Session, admin: User, listing_id: int, reason: str) -> None:
    """Take an unfinished listing down. Open reports about it are thereby upheld."""
    listing = _lock_listing(db, listing_id)
    if listing.status not in ACTIVE_STATUSES:
        raise ConflictError("Only a listing that has not been collected or closed can be removed")
    _take_down(db, admin, listing, reason)
    _close_reports(db, admin, listing, reason)
    audit_service.record(
        db,
        admin,
        AuditAction.LISTING_REMOVED,
        "listing",
        listing.id,
        f"Removed {_describe(listing)}. Reason: {reason}",
    )
    db.commit()


def _take_down(db: Session, admin: User, listing: DonationListing, reason: str) -> None:
    """Cancel a locked, unfinished listing and tell both sides."""
    claim = listing.active_request
    if claim:
        claim.status = RequestStatus.CANCELLED
        claim.closing_note = reason
        notification_service.removed_from_charity(db, listing, claim.charity, reason)
    notification_service.listing_removed(db, listing, reason)
    donation_service.release(db, listing, DonationStatus.CANCELLED, admin.id, reason)


def submit_report(
    db: Session,
    charity: Charity,
    user: User,
    listing_id: int,
    reason: ReportReason,
    details: str,
) -> ListingReport:
    """A charity may report what it has accepted before, or is being offered now."""
    listing = db.get(DonationListing, listing_id)
    if listing is None or not _concerns(listing, charity):
        raise NotFoundError("Donation not found")
    report = ListingReport(
        listing_id=listing.id,
        charity_id=charity.id,
        reported_by=user.id,
        reason=reason,
        details=details,
        status=ReportStatus.OPEN,
        created_at=clock.now(),
    )
    db.add(report)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise ConflictError("You have already reported this listing") from error
    return report


def _concerns(listing: DonationListing, charity: Charity) -> bool:
    if any(request.charity_id == charity.id for request in listing.requests):
        return True
    return (
        charity.verification_status == VerificationStatus.VERIFIED
        and listing.status == DonationStatus.AVAILABLE
        and listing.pickup_until > clock.now()
        and pairing.assess_pair(listing, charity).eligible
    )


def reported_listing_ids(db: Session, charity: Charity) -> set[int]:
    query = select(ListingReport.listing_id).where(ListingReport.charity_id == charity.id)
    return set(db.scalars(query))


def uphold_report(db: Session, admin: User, report_id: int, note: str) -> ListingReport:
    """Agree with a report. A listing that is still unfinished is removed."""
    report, listing = _lock_open_report(db, report_id)
    removed = listing.status in ACTIVE_STATUSES
    if removed:
        _take_down(db, admin, listing, note)
    _close_reports(db, admin, listing, note)
    outcome = " and removed the listing" if removed else ""
    audit_service.record(
        db,
        admin,
        AuditAction.REPORT_UPHELD,
        "report",
        report.id,
        f"Upheld a report about {_describe(listing)}{outcome}. Note: {note}",
    )
    db.commit()
    return report


def dismiss_report(db: Session, admin: User, report_id: int, note: str) -> ListingReport:
    report, listing = _lock_open_report(db, report_id)
    _resolve(db, admin, report, ReportStatus.DISMISSED, note)
    audit_service.record(
        db,
        admin,
        AuditAction.REPORT_DISMISSED,
        "report",
        report.id,
        f"Dismissed a report about {_describe(listing)}. Note: {note}",
    )
    db.commit()
    return report


def _lock_listing(db: Session, listing_id: int) -> DonationListing:
    listing = donation_service.lock_listing(db, listing_id)
    if listing is None:
        raise NotFoundError("Donation not found")
    return listing


def _lock_open_report(db: Session, report_id: int) -> tuple[ListingReport, DonationListing]:
    report = db.get(ListingReport, report_id)
    if report is None:
        raise NotFoundError("Report not found")
    # The listing is the lock: decisions about it happen one at a time.
    listing = _lock_listing(db, report.listing_id)
    db.refresh(report)
    if report.status != ReportStatus.OPEN:
        raise ConflictError("This report has already been decided")
    return report, listing


def _close_reports(db: Session, admin: User, listing: DonationListing, note: str) -> None:
    reports = db.scalars(
        select(ListingReport)
        .where(ListingReport.listing_id == listing.id, ListingReport.status == ReportStatus.OPEN)
        .execution_options(populate_existing=True)
    ).all()
    for report in reports:
        _resolve(db, admin, report, ReportStatus.UPHELD, note)


def _resolve(
    db: Session, admin: User, report: ListingReport, status: ReportStatus, note: str
) -> None:
    report.status = status
    report.resolution_note = note
    report.resolved_by = admin.id
    report.resolved_at = clock.now()
    notification_service.report_decided(db, report)


def _describe(listing: DonationListing) -> str:
    return f"listing {listing.id} ({listing.batch.product.name}, {listing.business.name})"
