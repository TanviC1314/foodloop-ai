"""What an administrator looks at: accounts, businesses, listings and reports. Read only."""

from collections import Counter, defaultdict
from dataclasses import dataclass

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.business import Business
from app.models.charity import Charity, VerificationStatus
from app.models.donation import DonationListing, DonationStatus
from app.models.inventory import InventoryBatch
from app.models.report import ListingReport, ReportStatus
from app.models.user import User, UserRole
from app.services import donation_service


@dataclass(frozen=True)
class Account:
    user: User
    organisation: str | None  # the business or charity it registered


@dataclass(frozen=True)
class BusinessCase:
    business: Business
    owner: User
    listings: int
    collected: int
    open_listings: int
    open_reports: int


def list_accounts(
    db: Session, role: UserRole | None, search: str | None, limit: int, offset: int
) -> tuple[int, list[Account]]:
    query = (
        select(User, func.coalesce(Business.name, Charity.name))
        .outerjoin(Business, Business.owner_id == User.id)
        .outerjoin(Charity, Charity.user_id == User.id)
    )
    if role:
        query = query.where(User.role == role)
    if search:
        query = query.where(
            or_(
                *(
                    column.icontains(search, autoescape=True)
                    for column in (User.full_name, User.email, Business.name, Charity.name)
                )
            )
        )
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(query.order_by(User.id.desc()).limit(limit).offset(offset)).all()
    return total, [Account(user, organisation) for user, organisation in rows]


def account(db: Session, user: User) -> Account:
    organisation = db.scalar(
        select(Business.name).where(Business.owner_id == user.id)
    ) or db.scalar(select(Charity.name).where(Charity.user_id == user.id))
    return Account(user, organisation)


def list_businesses(
    db: Session, search: str | None, limit: int, offset: int
) -> tuple[int, list[BusinessCase]]:
    query = select(Business, User).join(User, User.id == Business.owner_id)
    if search:
        query = query.where(
            or_(
                *(
                    column.icontains(search, autoescape=True)
                    for column in (Business.name, Business.city, User.email)
                )
            )
        )
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(query.order_by(Business.id.desc()).limit(limit).offset(offset)).all()
    ids = [business.id for business, _ in rows]

    statuses: dict[int, Counter[DonationStatus]] = defaultdict(Counter)
    for business_id, status, count in db.execute(
        select(DonationListing.business_id, DonationListing.status, func.count())
        .where(DonationListing.business_id.in_(ids))
        .group_by(DonationListing.business_id, DonationListing.status)
    ):
        statuses[business_id][status] = count
    reports = dict(
        db.execute(
            select(DonationListing.business_id, func.count())
            .join(ListingReport, ListingReport.listing_id == DonationListing.id)
            .where(DonationListing.business_id.in_(ids), ListingReport.status == ReportStatus.OPEN)
            .group_by(DonationListing.business_id)
        ).all()
    )
    return total, [
        BusinessCase(
            business,
            owner,
            listings=sum(statuses[business.id].values()),
            collected=statuses[business.id][DonationStatus.COLLECTED]
            + statuses[business.id][DonationStatus.COMPLETED],
            open_listings=statuses[business.id][DonationStatus.AVAILABLE],
            open_reports=reports.get(business.id, 0),
        )
        for business, owner in rows
    ]


def list_listings(
    db: Session,
    status: DonationStatus | None,
    business_id: int | None,
    limit: int,
    offset: int,
) -> tuple[int, list[DonationListing]]:
    conditions = []
    if status:
        conditions.append(DonationListing.status == status)
    if business_id:
        conditions.append(DonationListing.business_id == business_id)
    total = db.scalar(select(func.count()).select_from(DonationListing).where(*conditions))
    query = (
        donation_service.with_details(select(DonationListing))
        .where(*conditions)
        .order_by(DonationListing.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return total, list(db.scalars(query).unique())


def get_listing(db: Session, listing_id: int) -> DonationListing:
    query = (
        donation_service.with_details(select(DonationListing))
        .where(DonationListing.id == listing_id)
        .execution_options(populate_existing=True)
    )
    return db.scalars(query).unique().one()


def open_report_counts(db: Session, listing_ids: list[int]) -> dict[int, int]:
    return dict(
        db.execute(
            select(ListingReport.listing_id, func.count())
            .where(
                ListingReport.listing_id.in_(listing_ids),
                ListingReport.status == ReportStatus.OPEN,
            )
            .group_by(ListingReport.listing_id)
        ).all()
    )


def list_reports(
    db: Session, status: ReportStatus | None, limit: int, report_id: int | None = None
) -> list[ListingReport]:
    listing = selectinload(ListingReport.listing)
    query = select(ListingReport).options(
        listing.selectinload(DonationListing.business),
        listing.selectinload(DonationListing.batch).selectinload(InventoryBatch.product),
        selectinload(ListingReport.charity),
    )
    if status:
        query = query.where(ListingReport.status == status)
    if report_id:
        query = query.where(ListingReport.id == report_id)
    # The queue is worked oldest first; history is read newest first.
    order = ListingReport.id if status == ReportStatus.OPEN else ListingReport.id.desc()
    return list(
        db.scalars(query.order_by(order).limit(limit).execution_options(populate_existing=True))
    )


def waiting(db: Session) -> tuple[int, int]:
    """Charities awaiting a decision, and open reports."""
    charities = db.scalar(
        select(func.count())
        .select_from(Charity)
        .where(Charity.verification_status == VerificationStatus.PENDING)
    )
    reports = db.scalar(
        select(func.count())
        .select_from(ListingReport)
        .where(ListingReport.status == ReportStatus.OPEN)
    )
    return charities, reports
