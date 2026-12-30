"""In-app notifications.

A notification about a change is added in the same transaction as the change, so there is
never one without the other. The functions that report a change therefore do not commit.

There is no background scheduler. A collection reminder is written the first time anyone asks
for notifications after it falls due. That is enough while notifications appear only inside
the app; sending email would need a real scheduled job.
"""

from datetime import datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.core import clock
from app.core.errors import NotFoundError
from app.models.charity import Charity, VerificationStatus
from app.models.donation import (
    CollectionSchedule,
    DonationListing,
    DonationRequest,
    DonationStatus,
    RequestStatus,
)
from app.models.inventory import Unit
from app.models.notification import Notification, NotificationType
from app.models.report import ListingReport, ReportStatus
from app.models.user import User
from app.services import pairing

REMINDER_LEAD = timedelta(hours=2)

_PLURALS = {Unit.UNIT: "units", Unit.PACK: "packs", Unit.LITRE: "litres"}


def listing_opened(
    db: Session, listing: DonationListing, *, withdrawn_by: Charity | None = None
) -> None:
    """Tell every charity that could take this listing, whether it is new or open again."""
    title = "A donation is available again" if withdrawn_by else "New donation for you"
    body = (
        f"{_food(listing)} from {listing.business.name}, {listing.business.city}. "
        f"Pickup ends {_when(listing.pickup_until)}."
    )
    charities = pairing.active_charities(db)
    histories = pairing.histories(db, charities)
    for charity in charities:
        if withdrawn_by and charity.id == withdrawn_by.id:
            continue
        if pairing.assess_pair(listing, charity, histories[charity.id]).eligible:
            _add(db, charity.user_id, listing, NotificationType.NEW_MATCH, title, body)


def accepted(db: Session, listing: DonationListing, charity: Charity) -> None:
    _add(
        db,
        listing.business.owner_id,
        listing,
        NotificationType.DONATION_ACCEPTED,
        "Donation accepted",
        f"{charity.name} accepted {_food(listing)}. You will be told when they book a time.",
    )


def scheduled(
    db: Session,
    listing: DonationListing,
    charity: Charity,
    when: datetime,
    collector: str,
    *,
    changed: bool,
) -> None:
    _add(
        db,
        listing.business.owner_id,
        listing,
        NotificationType.COLLECTION_SCHEDULED,
        "Collection time changed" if changed else "Collection scheduled",
        f"{charity.name} will collect {_food(listing)} on {_when(when)}. Collector: {collector}.",
    )


def withdrawn(
    db: Session,
    listing: DonationListing,
    charity: Charity,
    reason: str | None,
    *,
    reopened: bool,
) -> None:
    outcome = "It is available again." if reopened else "The pickup window has ended."
    why = f" Reason: {_sentence(reason)}" if reason else ""
    _add(
        db,
        listing.business.owner_id,
        listing,
        NotificationType.CLAIM_WITHDRAWN,
        "A charity withdrew",
        f"{charity.name} will not collect {_food(listing)}. {outcome}{why}",
    )


def cancelled(db: Session, listing: DonationListing, charity: Charity, reason: str) -> None:
    _add(
        db,
        charity.user_id,
        listing,
        NotificationType.DONATION_CANCELLED,
        "Donation cancelled",
        f"{listing.business.name} cancelled {_food(listing)}, so please do not collect it. "
        f"Reason: {_sentence(reason)}",
    )


def removed_from_charity(
    db: Session, listing: DonationListing, charity: Charity, reason: str
) -> None:
    _add(
        db,
        charity.user_id,
        listing,
        NotificationType.DONATION_CANCELLED,
        "Donation removed",
        f"{_food(listing)} from {listing.business.name} has been removed, so please do not "
        f"collect it. Reason: {_sentence(reason)}",
    )


def listing_removed(db: Session, listing: DonationListing, reason: str) -> None:
    _add(
        db,
        listing.business.owner_id,
        listing,
        NotificationType.LISTING_REMOVED,
        "An administrator removed your listing",
        f"{_food(listing)} is no longer offered. Reason: {_sentence(reason)}",
    )


def claim_removed(
    db: Session, listing: DonationListing, charity: Charity, *, reopened: bool
) -> None:
    outcome = "It is available again." if reopened else "The pickup window has ended."
    _add(
        db,
        listing.business.owner_id,
        listing,
        NotificationType.CLAIM_WITHDRAWN,
        "A charity can no longer collect",
        f"{charity.name} will not collect {_food(listing)}: its account has been suspended. "
        f"{outcome}",
    )


def report_decided(db: Session, report: ListingReport) -> None:
    listing = report.listing
    verdict = "upheld" if report.status == ReportStatus.UPHELD else "not upheld"
    _add(
        db,
        report.reported_by,
        listing,
        NotificationType.REPORT_DECIDED,
        "Your report was reviewed",
        f"Your report about {_food(listing)} from {listing.business.name} was {verdict}. "
        f"{_sentence(report.resolution_note)}",
    )


def charity_decided(db: Session, charity: Charity, reason: str | None) -> None:
    if charity.verification_status == VerificationStatus.VERIFIED:
        kind = NotificationType.CHARITY_VERIFIED
        title = "Your organisation is verified"
        body = "You can now see the donations that fit your profile, and accept them."
    else:
        kind = NotificationType.CHARITY_REJECTED
        title = "Your organisation is not verified"
        body = (
            f"{_sentence(reason or 'No reason was given.')} You cannot see or accept new "
            "donations. Correct your name or registration number on the Profile screen to "
            "have it checked again."
        )
    _add(db, charity.user_id, None, kind, title, body)


def send_due_reminders(db: Session) -> int:
    """Remind both sides of collections that are close or overdue. Safe to call often."""
    due = db.execute(
        select(DonationListing, DonationRequest, CollectionSchedule)
        .join(DonationRequest, DonationRequest.listing_id == DonationListing.id)
        .join(CollectionSchedule, CollectionSchedule.request_id == DonationRequest.id)
        .where(
            DonationListing.status == DonationStatus.COLLECTION_SCHEDULED,
            DonationRequest.status == RequestStatus.ACTIVE,
            CollectionSchedule.reminder_sent_at.is_(None),
            CollectionSchedule.scheduled_at <= clock.now() + REMINDER_LEAD,
        )
        .order_by(CollectionSchedule.id)
        # Locking the schedule is what stops two requests sending the same reminder.
        .with_for_update(skip_locked=True, of=[DonationListing, CollectionSchedule])
        .execution_options(populate_existing=True)
    ).all()
    for listing, claim, schedule in due:
        food, when = _food(listing), _when(schedule.scheduled_at)
        _add(
            db,
            claim.charity.user_id,
            listing,
            NotificationType.COLLECTION_REMINDER,
            "Collection reminder",
            f"Collect {food} from {listing.business.name}, {listing.business.address}, on {when}.",
        )
        _add(
            db,
            listing.business.owner_id,
            listing,
            NotificationType.COLLECTION_REMINDER,
            "Collection reminder",
            f"{claim.charity.name} is due to collect {food} on {when}. "
            f"Collector: {schedule.collector_name}.",
        )
        schedule.reminder_sent_at = clock.now()
    if due:
        db.commit()
    return len(due)


def list_notifications(db: Session, user: User, limit: int) -> list[Notification]:
    query = (
        select(Notification)
        .where(Notification.user_id == user.id)
        .options(selectinload(Notification.listing))
        .order_by(Notification.id.desc())
        .limit(limit)
    )
    return list(db.scalars(query))


def unread_count(db: Session, user: User) -> int:
    return db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
    )


def mark_read(db: Session, user: User, notification_id: int) -> None:
    notification = db.get(Notification, notification_id)
    if notification is None or notification.user_id != user.id:
        raise NotFoundError("Notification not found")
    if notification.read_at is None:
        notification.read_at = clock.now()
        db.commit()


def mark_all_read(db: Session, user: User, up_to_id: int) -> None:
    """Only up to the newest one the user was shown, so a later arrival stays unread."""
    db.execute(
        update(Notification)
        .where(
            Notification.user_id == user.id,
            Notification.read_at.is_(None),
            Notification.id <= up_to_id,
        )
        .values(read_at=clock.now())
    )
    db.commit()


def _add(
    db: Session,
    user_id: int,
    listing: DonationListing | None,
    kind: NotificationType,
    title: str,
    body: str,
) -> None:
    db.add(
        Notification(
            user_id=user_id,
            listing_id=listing.id if listing else None,
            type=kind,
            title=title,
            body=body,
            created_at=clock.now(),
        )
    )


def _food(listing: DonationListing) -> str:
    """For example "5 units of Sourdough loaf" or "2.5 kg of Apples"."""
    product = listing.batch.product
    unit = product.unit if listing.quantity == 1 else _PLURALS.get(product.unit, product.unit)
    return f"{listing.quantity.normalize():f} {unit} of {product.name}"


def _when(moment: datetime) -> str:
    return f"{moment.astimezone(clock.zone()):%d %b at %H:%M}"


def _sentence(text: str) -> str:
    return text if text.endswith((".", "!", "?")) else f"{text}."
