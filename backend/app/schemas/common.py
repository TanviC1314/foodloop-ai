import re
from typing import Annotated, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


# NUL cannot be stored by PostgreSQL, and half of a surrogate pair is not text at all.
_UNSTORABLE = re.compile("[\x00\ud800-\udfff]")


def _check_storable(value: object) -> None:
    if isinstance(value, str) and _UNSTORABLE.search(value):
        raise ValueError("Contains a character that cannot be stored")
    if isinstance(value, list):
        for item in value:
            _check_storable(item)


class RequestModel(BaseModel):
    """Unknown fields are rejected so client mistakes are not silently ignored."""

    model_config = ConfigDict(extra="forbid")

    @field_validator("*", mode="before")
    @classmethod
    def storable(cls, value: object) -> object:
        _check_storable(value)
        return value


class ResponseModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LocatedRequest(RequestModel):
    """A request with an optional location, in decimal degrees."""

    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def check_location(self) -> Self:
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Give both latitude and longitude, or neither")
        return self
