from datetime import time
from typing import Annotated, Self

from pydantic import Field, StringConstraints, model_validator

from app.models.charity import VerificationStatus
from app.models.inventory import ProductCategory
from app.schemas.common import LocatedRequest, LongText, ResponseModel, ShortText

RegistrationNumber = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=3, max_length=40)
]


class CharityRequest(LocatedRequest):
    name: ShortText
    # As on the official register. An administrator checks it before donations are shown.
    registration_number: RegistrationNumber
    address: LongText
    city: ShortText
    accepted_categories: list[ProductCategory] = Field(min_length=1)
    has_refrigeration: bool = False
    has_freezer: bool = False
    collect_from: time
    collect_until: time
    max_collections_per_day: int = Field(ge=1, le=100)
    max_travel_km: int = Field(default=10, ge=1, le=200)

    @model_validator(mode="after")
    def check_window(self) -> Self:
        if self.collect_from.tzinfo or self.collect_until.tzinfo:
            raise ValueError("Collection times are local times without a timezone")
        if self.collect_until <= self.collect_from:
            raise ValueError("Collection must end after it starts")
        return self


class CharityResponse(ResponseModel):
    id: int
    name: str
    registration_number: str | None
    verification_status: VerificationStatus
    verification_note: str | None  # why it was rejected
    address: str
    city: str
    latitude: float | None
    longitude: float | None
    accepted_categories: list[ProductCategory]
    has_refrigeration: bool
    has_freezer: bool
    collect_from: time
    collect_until: time
    max_collections_per_day: int
    max_travel_km: int
