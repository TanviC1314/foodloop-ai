from pydantic import Field

from app.models.business import BusinessType
from app.schemas.common import LongText, RequestModel, ResponseModel, ShortText


class BusinessRequest(RequestModel):
    name: ShortText
    business_type: BusinessType
    address: LongText
    city: ShortText
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


class BusinessResponse(ResponseModel):
    id: int
    name: str
    business_type: BusinessType
    address: str
    city: str
    latitude: float | None
    longitude: float | None
