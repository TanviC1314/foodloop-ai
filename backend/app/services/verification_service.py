"""An administrator's decisions on charities, and the record of them.

Until a charity is verified it cannot see donations, be offered them or accept them, because
a listing tells it which business has surplus food and where. The software does not check
a registration number itself: the administrator compares it with the official register.

Decisions lock the charity row, so two administrators cannot decide at once.
"""

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import BusinessRuleError, ConflictError, NotFoundError
from app.models.audit import AuditAction, AuditLog
from app.models.charity import Charity, VerificationStatus
from app.models.donation import DonationListing, DonationRequest, RequestStatus
from app.models.user import User
from app.services import collection_service, notification_service


@dataclass(frozen=True)
class CharityCase:
    """A charity as an administrator needs to see it."""

    charity: Charity
    user: User
    holding: int  # donations it has accepted and not yet collected
    same_number: int  # other accounts that gave the same registration number


def list_cases(
    db: Session, status: VerificationStatus | None = None, charity_id: int | None = None
) -> list[CharityCase]:
    query = select(Charity, User).join(User, User.id == Charity.user_id)
    if status:
        query = query.where(Charity.verification_status == status)
    if charity_id:
        query = query.where(Charity.id == charity_id)
    # Oldest first: whoever has waited longest is seen first.
    rows = db.execute(query.order_by(Charity.id)).all()

    holding = dict(
        db.execute(
            select(DonationRequest.charity_id, func.count())
            .join(DonationListing, DonationListing.id == DonationRequest.listing_id)
            .where(
                DonationRequest.status == RequestStatus.ACTIVE,
                DonationListing.status.in_(collection_service.HELD),
            )
            .group_by(DonationRequest.charity_id)
        ).all()
    )
    number = func.lower(func.trim(Charity.registration_number))
    shared = dict(
        db.execute(select(number, func.count()).where(number.is_not(None)).group_by(number)).all()
    )
    return [
        CharityCase(
            charity,
            user,
            holding.get(charity.id, 0),
            shared.get(_normalise(charity.registration_number), 1) - 1,
        )
        for charity, user in rows
    ]


def verify(db: Session, admin: User, charity_id: int) -> CharityCase:
    charity = _lock(db, charity_id)
    if charity.verification_status == VerificationStatus.VERIFIED:
        raise ConflictError("This organisation is already verified")
    if not charity.registration_number:
        raise BusinessRuleError("It has given no registration number, so there is nothing to check")
    _decide(db, admin, charity, VerificationStatus.VERIFIED, None)
    return _case(db, charity)


def reject(db: Session, admin: User, charity_id: int, reason: str) -> CharityCase:
    """Refuse, or withdraw an earlier verification. Donations already accepted stay with it."""
    charity = _lock(db, charity_id)
    if charity.verification_status == VerificationStatus.REJECTED:
        raise ConflictError("This organisation is already rejected")
    _decide(db, admin, charity, VerificationStatus.REJECTED, reason)
    return _case(db, charity)


def list_log(db: Session, limit: int) -> list[AuditLog]:
    return list(db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)))


def record(
    db: Session,
    actor: User,
    action: AuditAction,
    charity: Charity,
    detail: str,
) -> None:
    db.add(
        AuditLog(
            actor_id=actor.id,
            action=action,
            target_type="charity",
            target_id=charity.id,
            detail=detail[:600],
            created_at=clock.now(),
        )
    )


def _lock(db: Session, charity_id: int) -> Charity:
    charity = db.scalar(
        select(Charity)
        .where(Charity.id == charity_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if charity is None:
        raise NotFoundError("Charity not found")
    return charity


def _decide(
    db: Session,
    admin: User,
    charity: Charity,
    status: VerificationStatus,
    reason: str | None,
) -> None:
    verified = status == VerificationStatus.VERIFIED
    charity.verification_status = status
    charity.verification_note = reason
    charity.verification_decided_at = clock.now()
    summary = f"{charity.name}, registration number {charity.registration_number or 'none'}"
    record(
        db,
        admin,
        AuditAction.CHARITY_VERIFIED if verified else AuditAction.CHARITY_REJECTED,
        charity,
        f"{'Verified' if verified else 'Rejected'} {summary}"
        + (f". Reason: {reason}" if reason else ""),
    )
    notification_service.charity_decided(db, charity, reason)
    db.commit()


def _case(db: Session, charity: Charity) -> CharityCase:
    [case] = list_cases(db, charity_id=charity.id)
    return case


def _normalise(number: str | None) -> str | None:
    return number.strip().lower() if number else None
