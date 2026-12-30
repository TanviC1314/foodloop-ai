from fastapi import APIRouter, Request, status

from app.api.deps import CurrentUser, DbSession
from app.core.security import create_access_token
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    PasswordChangeRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


def _token_response(user: User) -> TokenResponse:
    return TokenResponse(
        access_token=create_access_token(user.id, user.token_version),
        user=UserResponse.model_validate(user),
    )


def _client_address(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(data: RegisterRequest, db: DbSession) -> TokenResponse:
    return _token_response(auth_service.register_user(db, data))


@router.post("/login", response_model=TokenResponse)
def login(data: LoginRequest, request: Request, db: DbSession) -> TokenResponse:
    return _token_response(auth_service.authenticate(db, data, _client_address(request)))


@router.post("/password", response_model=TokenResponse)
def change_password(
    data: PasswordChangeRequest, request: Request, db: DbSession, user: CurrentUser
) -> TokenResponse:
    """Changes the password, signs out other sessions and returns a new token for this one."""
    changed = auth_service.change_password(db, user, data, _client_address(request))
    return _token_response(changed)


@router.get("/me", response_model=UserResponse)
def me(user: CurrentUser) -> User:
    return user
