from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AuthenticationError, PermissionDeniedError
from app.core.security import decode_access_token
from app.models.business import Business
from app.models.charity import Charity
from app.models.user import User, UserRole
from app.services import (
    business_service,
    charity_service,
    donation_service,
    notification_service,
)

bearer_scheme = HTTPBearer(auto_error=False)

DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(
    request: Request,
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> User:
    if credentials is None:
        raise AuthenticationError("Authentication required")
    user_id, version = decode_access_token(credentials.credentials)
    user = db.get(User, user_id)
    if user is None or not user.is_active or user.token_version != version:
        raise AuthenticationError("Invalid or expired token")
    request.state.user_id = user.id  # for the request log
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_role(*roles: UserRole) -> Callable[[User], User]:
    def check(user: CurrentUser) -> User:
        if user.role not in roles:
            raise PermissionDeniedError("Your role cannot perform this action")
        return user

    return check


CurrentOwner = Annotated[User, Depends(require_role(UserRole.OWNER))]


def get_current_business(db: DbSession, owner: CurrentOwner) -> Business:
    return business_service.get_owned_business(db, owner)


CurrentBusiness = Annotated[Business, Depends(get_current_business)]


CurrentCharityUser = Annotated[User, Depends(require_role(UserRole.CHARITY))]


def get_current_charity(db: DbSession, user: CurrentCharityUser) -> Charity:
    return charity_service.get_own_charity(db, user)


CurrentCharity = Annotated[Charity, Depends(get_current_charity)]


def get_verified_charity(charity: CurrentCharity) -> Charity:
    charity_service.require_verified(charity)
    return charity


VerifiedCharity = Annotated[Charity, Depends(get_verified_charity)]

CurrentAdmin = Annotated[User, Depends(require_role(UserRole.ADMIN))]


def release_expired_donations(db: DbSession) -> None:
    donation_service.expire_due_listings(db)


def send_due_reminders(db: DbSession) -> None:
    notification_service.send_due_reminders(db)
