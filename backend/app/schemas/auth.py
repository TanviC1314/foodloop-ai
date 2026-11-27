from typing import Literal

from pydantic import EmailStr, Field, field_validator

from app.models.user import UserRole
from app.schemas.common import RequestModel, ResponseModel, ShortText


class RegisterRequest(RequestModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    full_name: ShortText
    # Admins are deliberately not self-registrable.
    role: Literal[UserRole.OWNER, UserRole.CHARITY] = UserRole.OWNER

    @field_validator("password")
    @classmethod
    def fits_bcrypt_limit(cls, value: str) -> str:
        if len(value.encode()) > 72:
            raise ValueError("Password must be at most 72 bytes")
        return value


class LoginRequest(RequestModel):
    email: EmailStr
    password: str = Field(max_length=72)


class UserResponse(ResponseModel):
    id: int
    email: str
    full_name: str
    role: UserRole


class TokenResponse(ResponseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserResponse
