from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.models.business import Business
from app.models.user import User
from app.schemas.business import BusinessRequest


def get_owned_business(db: Session, owner: User) -> Business:
    business = db.scalar(select(Business).where(Business.owner_id == owner.id))
    if business is None:
        raise NotFoundError("Register your business first")
    return business


def create_business(db: Session, owner: User, data: BusinessRequest) -> Business:
    business = Business(owner_id=owner.id, **data.model_dump())
    db.add(business)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise ConflictError("You have already registered a business") from error
    return business


def update_business(db: Session, business: Business, data: BusinessRequest) -> Business:
    for field, value in data.model_dump().items():
        setattr(business, field, value)
    db.commit()
    return business
