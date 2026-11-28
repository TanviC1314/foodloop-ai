from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UTCDateTime, str_enum
from app.models.business import Business
from app.models.inventory import InventoryBatch, Quantity
from app.models.user import User


class DonationStatus(StrEnum):
    """The whole lifecycle. Acceptance and collection are not reachable yet."""

    AVAILABLE = "available"
    ACCEPTED = "accepted"
    COLLECTION_SCHEDULED = "collection_scheduled"
    COLLECTED = "collected"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


# While a listing is in one of these, its food is set aside but still on the premises.
ACTIVE_STATUSES = (
    DonationStatus.AVAILABLE,
    DonationStatus.ACCEPTED,
    DonationStatus.COLLECTION_SCHEDULED,
)


class DonationListing(TimestampMixin, Base):
    """A quantity of one stock batch offered for collection."""

    __tablename__ = "donation_listings"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("pickup_until > pickup_from", name="pickup_window_ordered"),
        Index("ix_donation_listings_status_pickup_until", "status", "pickup_until"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"), index=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("inventory_batches.id"), index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    quantity: Mapped[Decimal] = mapped_column(Quantity)
    status: Mapped[DonationStatus] = mapped_column(str_enum(DonationStatus))
    pickup_from: Mapped[datetime] = mapped_column(UTCDateTime)
    pickup_until: Mapped[datetime] = mapped_column(UTCDateTime)
    notes: Mapped[str | None] = mapped_column(String(500))

    business: Mapped[Business] = relationship()
    batch: Mapped[InventoryBatch] = relationship()
    history: Mapped[list["DonationStatusHistory"]] = relationship(
        cascade="all, delete-orphan", order_by="DonationStatusHistory.id"
    )


class DonationStatusHistory(Base):
    """Append-only: every status a listing has had, when, and who caused it."""

    __tablename__ = "donation_status_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    listing_id: Mapped[int] = mapped_column(
        ForeignKey("donation_listings.id", ondelete="CASCADE"), index=True
    )
    from_status: Mapped[DonationStatus | None] = mapped_column(
        str_enum(DonationStatus, "from_status")
    )
    to_status: Mapped[DonationStatus] = mapped_column(str_enum(DonationStatus, "to_status"))
    # Empty when the system made the change, for example on expiry.
    changed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    note: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, server_default=func.now())

    user: Mapped[User | None] = relationship()
