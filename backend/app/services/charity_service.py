from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.models.charity import Charity, CharityCategory
from app.models.user import User
from app.schemas.charity import CharityRequest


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


def update_charity(db: Session, charity: Charity, data: CharityRequest) -> Charity:
    _apply(charity, data)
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
