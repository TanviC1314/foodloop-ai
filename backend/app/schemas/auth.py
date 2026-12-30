from typing import Annotated, Literal

from pydantic import AfterValidator, EmailStr, Field

from app.models.user import UserRole
from app.schemas.common import RequestModel, ResponseModel, ShortText


def _fits_bcrypt_limit(value: str) -> str:
    if len(value.encode()) > 72:
        raise ValueError("Password must be at most 72 bytes")
    return value


NewPassword = Annotated[str, Field(min_length=8, max_length=72), AfterValidator(_fits_bcrypt_limit)]


class RegisterRequest(RequestModel):
    email: EmailStr
    password: NewPassword
    full_name: ShortText
    # Admins are deliberately not self-registrable.
    role: Literal[UserRole.OWNER, UserRole.CHARITY] = UserRole.OWNER


class LoginRequest(RequestModel):
    email: EmailStr
    password: str = Field(max_length=72)


class PasswordChangeRequest(RequestModel):
    current_password: str = Field(max_length=72)
    new_password: NewPassword


class UserResponse(ResponseModel):
    id: int
    email: str
    full_name: str
    role: UserRole


class TokenResponse(ResponseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserResponse
