from fastapi import APIRouter, status

from app.api.deps import CurrentBusiness, CurrentOwner, DbSession
from app.models.business import Business
from app.schemas.business import BusinessRequest, BusinessResponse
from app.services import business_service

router = APIRouter(prefix="/businesses", tags=["businesses"])


@router.post("", response_model=BusinessResponse, status_code=status.HTTP_201_CREATED)
def create_business(data: BusinessRequest, db: DbSession, owner: CurrentOwner) -> Business:
    return business_service.create_business(db, owner, data)


@router.get("/me", response_model=BusinessResponse)
def get_my_business(business: CurrentBusiness) -> Business:
    return business


@router.put("/me", response_model=BusinessResponse)
def update_my_business(data: BusinessRequest, db: DbSession, business: CurrentBusiness) -> Business:
    return business_service.update_business(db, business, data)
