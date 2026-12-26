from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, PermissionDeniedError
from app.models.audit import AuditAction
from app.models.charity import Charity, CharityCategory, VerificationStatus
from app.models.user import User
from app.schemas.charity import CharityRequest
from app.services import audit_service


def get_own_charity(db: Session, user: User) -> Charity:
    charity = db.scalar(select(Charity).where(Charity.user_id == user.id))
    if charity is None:
        raise NotFoundError("Register your organisation first")
    return charity


def create_charity(db: Session, user: User, data: CharityRequest) -> Charity:
    charity = Charity(user_id=user.id)
    _apply(charity, data)
    db.add(charity)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise ConflictError("You have already registered an organisation") from error
    return charity


def require_verified(charity: Charity) -> None:
    if charity.verification_status != VerificationStatus.VERIFIED:
        raise PermissionDeniedError("Your organisation has not been verified yet")


def update_charity(db: Session, user: User, charity: Charity, data: CharityRequest) -> Charity:
    changed = _identity(charity.name, charity.registration_number) != _identity(
        data.name, data.registration_number
    )
    before = charity.verification_status
    _apply(charity, data)
    if changed and before != VerificationStatus.PENDING:
        # What was checked has changed, so it must be checked again.
        charity.verification_status = VerificationStatus.PENDING
        charity.verification_note = None
        charity.verification_decided_at = None
        audit_service.record(
            db,
            user,
            AuditAction.CHARITY_RESUBMITTED,
            "charity",
            charity.id,
            f"Changed name or registration number while {before.value}: "
            f"{charity.name}, registration number {data.registration_number}",
        )
    db.commit()
    return charity


def _apply(charity: Charity, data: CharityRequest) -> None:
    for field, value in data.model_dump(exclude={"accepted_categories"}).items():
        setattr(charity, field, value)
    # Keep rows that stay, so an unchanged category is not deleted and re-inserted.
    existing = {row.category: row for row in charity.categories}
    charity.categories = [
        existing.get(category) or CharityCategory(category=category)
        for category in sorted(set(data.accepted_categories))
    ]


def _identity(name: str, registration_number: str | None) -> tuple[str, str]:
    """What verification rests on, ignoring case and spacing."""
    return (
        " ".join(name.split()).casefold(),
        " ".join((registration_number or "").split()).casefold(),
    )
