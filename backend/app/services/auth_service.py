import logging

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AuthenticationError, BusinessRuleError, ConflictError
from app.core.security import hash_password, verify_password
from app.core.throttle import limiter
from app.models.user import User, UserRole
from app.schemas.auth import LoginRequest, PasswordChangeRequest, RegisterRequest

logger = logging.getLogger("foodloop.auth")

# Verified when the email is unknown, so response time does not reveal which accounts exist.
_DUMMY_HASH = hash_password("not-a-real-password")


def register_user(db: Session, data: RegisterRequest) -> User:
    user = User(
        email=data.email.lower(),
        password_hash=hash_password(data.password),
        full_name=data.full_name,
        role=data.role,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise ConflictError("An account with this email already exists") from error
    return user


def authenticate(db: Session, data: LoginRequest, client: str) -> User:
    email = data.email.lower()
    limiter.start(email, client)
    user = db.scalar(select(User).where(User.email == email))
    password_ok = verify_password(data.password, user.password_hash if user else _DUMMY_HASH)
    if user is None or not password_ok or not user.is_active:
        _note("sign-in refused", user)
        raise AuthenticationError("Incorrect email or password")
    limiter.succeeded(email, client)
    return user


def change_password(db: Session, user: User, data: PasswordChangeRequest, client: str) -> User:
    """Set a new password and end every session, including the one asking."""
    # Guessing the current password with a stolen token is limited too.
    limiter.start(user.email, client)
    old_hash = user.password_hash
    if not verify_password(data.current_password, old_hash):
        _note("password change refused", user)
        # Not 401: the session is fine, and the web client would sign the user out.
        raise BusinessRuleError("The current password is not correct")
    limiter.succeeded(user.email, client)
    if data.new_password == data.current_password:
        raise BusinessRuleError("The new password is the same as the current one")

    changed = db.execute(
        update(User)
        # Only if nobody changed it since it was checked.
        .where(User.id == user.id, User.password_hash == old_hash)
        .values(
            password_hash=hash_password(data.new_password),
            token_version=User.token_version + 1,
        )
        .execution_options(synchronize_session=False)
    )
    if changed.rowcount != 1:
        db.rollback()
        raise ConflictError("The password was changed somewhere else. Sign in again")
    db.commit()
    db.refresh(user)
    _note("password changed", user, logging.INFO)
    return user


def _note(event: str, user: User | None, level: int = logging.WARNING) -> None:
    # The account's number only: an email that was typed wrongly is nobody's business.
    logger.log(level, event, extra={"fields": {"user_id": user.id if user else None}})


def require_active(db: Session, user_id: int) -> None:
    """Hold a shared lock on the account while it starts something new.

    A suspension takes a conflicting lock, so it either waits for this to finish and then
    deals with the result, or goes first and is seen here.
    """
    active = db.scalar(select(User.is_active).where(User.id == user_id).with_for_update(read=True))
    if not active:
        raise AuthenticationError("This account has been suspended")


def create_admin(db: Session, email: str, password: str, full_name: str) -> User:
    """Administrators cannot register through the API; only an operator can make one."""
    user = User(
        email=email.lower(),
        password_hash=hash_password(password),
        full_name=full_name,
        role=UserRole.ADMIN,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise ConflictError("An account with this email already exists") from error
    return user
