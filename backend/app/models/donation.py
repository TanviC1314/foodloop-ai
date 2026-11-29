from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UTCDateTime, str_enum
from app.models.business import Business
from app.models.charity import Charity
from app.models.inventory import InventoryBatch, Quantity
from app.models.user import User


class DonationStatus(StrEnum):
    """Available, accepted, scheduled, collected, completed; or cancelled or expired."""

    AVAILABLE = "available"
    ACCEPTED = "accepted"
    COLLECTION_SCHEDULED = "collection_scheduled"
    COLLECTED = "collected"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class RequestStatus(StrEnum):
    ACTIVE = "active"  # the charity holds the donation, or has collected it
    WITHDRAWN = "withdrawn"  # the charity gave it up
    CANCELLED = "cancelled"  # the business cancelled the listing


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
    requests: Mapped[list["DonationRequest"]] = relationship(
        back_populates="listing", cascade="all, delete-orphan", order_by="DonationRequest.id"
    )

    @property
    def active_request(self) -> "DonationRequest | None":
        return next((r for r in self.requests if r.status == RequestStatus.ACTIVE), None)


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


class DonationRequest(TimestampMixin, Base):
    """A charity's claim on a listing."""

    __tablename__ = "donation_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    listing_id: Mapped[int] = mapped_column(
        ForeignKey("donation_listings.id", ondelete="CASCADE"), index=True
    )
    charity_id: Mapped[int] = mapped_column(ForeignKey("charities.id"), index=True)
    requested_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    status: Mapped[RequestStatus] = mapped_column(str_enum(RequestStatus))
    match_score: Mapped[int]  # as it was when accepted
    closing_note: Mapped[str | None] = mapped_column(String(255))

    listing: Mapped[DonationListing] = relationship(back_populates="requests")
    charity: Mapped[Charity] = relationship()
    schedule: Mapped["CollectionSchedule | None"] = relationship(cascade="all, delete-orphan")


# The database itself refuses a second claim on a listing that is already held.
Index(
    "uq_donation_requests_active_listing",
    DonationRequest.listing_id,
    unique=True,
    postgresql_where=text("status = 'active'"),
    sqlite_where=text("status = 'active'"),
)


class CollectionSchedule(TimestampMixin, Base):
    """When a charity intends to collect."""

    __tablename__ = "collection_schedules"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(
        ForeignKey("donation_requests.id", ondelete="CASCADE"), unique=True
    )
    scheduled_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    collector_name: Mapped[str] = mapped_column(String(120))
    # Set once reminded, or when the time was booked too close to need a reminder.
    reminder_sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
