from datetime import datetime, time
from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UTCDateTime, str_enum
from app.models.inventory import ProductCategory


class VerificationStatus(StrEnum):
    PENDING = "pending"  # not yet checked by an administrator
    VERIFIED = "verified"
    REJECTED = "rejected"


class Charity(TimestampMixin, Base):
    """A charity or collection partner, and what it is able to take."""

    __tablename__ = "charities"
    __table_args__ = (
        CheckConstraint("collect_until > collect_from", name="collection_window_ordered"),
        CheckConstraint("max_collections_per_day > 0", name="capacity_positive"),
        CheckConstraint("max_travel_km > 0", name="travel_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    address: Mapped[str] = mapped_column(String(255))
    city: Mapped[str] = mapped_column(String(120), index=True)
    latitude: Mapped[float | None]
    longitude: Mapped[float | None]
    # How far, in a straight line, it will travel when both locations are known.
    max_travel_km: Mapped[int] = mapped_column(default=10, server_default="10")
    has_refrigeration: Mapped[bool]
    has_freezer: Mapped[bool]
    # Local times of day between which the partner can collect.
    collect_from: Mapped[time]
    collect_until: Mapped[time]
    max_collections_per_day: Mapped[int]

    # What an administrator compares with the official register. Empty for charities that
    # registered before verification existed.
    registration_number: Mapped[str | None] = mapped_column(String(40))
    verification_status: Mapped[VerificationStatus] = mapped_column(
        str_enum(VerificationStatus),
        default=VerificationStatus.PENDING,
        server_default=VerificationStatus.PENDING.value,
    )
    verification_note: Mapped[str | None] = mapped_column(String(255))  # why rejected
    verification_decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    categories: Mapped[list["CharityCategory"]] = relationship(
        cascade="all, delete-orphan", order_by="CharityCategory.category"
    )

    @property
    def accepted_categories(self) -> list[ProductCategory]:
        return [row.category for row in self.categories]


class CharityCategory(Base):
    __tablename__ = "charity_categories"

    charity_id: Mapped[int] = mapped_column(
        ForeignKey("charities.id", ondelete="CASCADE"), primary_key=True
    )
    category: Mapped[ProductCategory] = mapped_column(str_enum(ProductCategory), primary_key=True)
