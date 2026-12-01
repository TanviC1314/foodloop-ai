from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AuthenticationError, ConflictError
from app.core.security import hash_password, verify_password
from app.models.user import User, UserRole
from app.schemas.auth import LoginRequest, RegisterRequest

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


def authenticate(db: Session, data: LoginRequest) -> User:
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    password_ok = verify_password(data.password, user.password_hash if user else _DUMMY_HASH)
    if user is None or not password_ok or not user.is_active:
        raise AuthenticationError("Incorrect email or password")
    return user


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
