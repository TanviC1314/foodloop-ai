from app.models.business import BusinessType
from app.schemas.common import LocatedRequest, LongText, ResponseModel, ShortText


class BusinessRequest(LocatedRequest):
    name: ShortText
    business_type: BusinessType
    address: LongText
    city: ShortText


class BusinessResponse(ResponseModel):
    id: int
    name: str
    business_type: BusinessType
    address: str
    city: str
    latitude: float | None
    longitude: float | None
