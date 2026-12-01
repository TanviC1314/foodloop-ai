from fastapi import APIRouter, status

from app.api.deps import CurrentCharity, CurrentCharityUser, DbSession
from app.models.charity import Charity
from app.schemas.charity import CharityRequest, CharityResponse
from app.services import charity_service

router = APIRouter(prefix="/charities", tags=["charities"])


@router.post("", response_model=CharityResponse, status_code=status.HTTP_201_CREATED)
def create_charity(data: CharityRequest, db: DbSession, user: CurrentCharityUser) -> Charity:
    return charity_service.create_charity(db, user, data)


@router.get("/me", response_model=CharityResponse)
def get_my_charity(charity: CurrentCharity) -> Charity:
    return charity


@router.put("/me", response_model=CharityResponse)
def update_my_charity(
    data: CharityRequest, db: DbSession, charity: CurrentCharity, user: CurrentCharityUser
) -> Charity:
    return charity_service.update_charity(db, user, charity, data)
