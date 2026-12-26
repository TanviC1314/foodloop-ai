from datetime import datetime
from enum import StrEnum

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, UTCDateTime, str_enum
from app.models.charity import Charity
from app.models.donation import DonationListing


class ReportReason(StrEnum):
    FOOD_SAFETY = "food_safety"
    INACCURATE = "inaccurate"  # not what the listing said
    UNAVAILABLE = "unavailable"  # not there to be collected
    OTHER = "other"


class ReportStatus(StrEnum):
    OPEN = "open"
    DISMISSED = "dismissed"
    UPHELD = "upheld"


class ListingReport(Base):
    """A charity's complaint about a listing, for an administrator to review."""

    __tablename__ = "listing_reports"
    # One per charity per listing, so a single account cannot flood the queue.
    __table_args__ = (
        UniqueConstraint("listing_id", "charity_id", name="uq_listing_reports_listing_charity"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("donation_listings.id", ondelete="CASCADE"))
    charity_id: Mapped[int] = mapped_column(ForeignKey("charities.id"), index=True)
    reported_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[ReportReason] = mapped_column(str_enum(ReportReason))
    details: Mapped[str] = mapped_column(String(1000))
    status: Mapped[ReportStatus] = mapped_column(str_enum(ReportStatus), index=True)
    resolution_note: Mapped[str | None] = mapped_column(String(255))
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)

    listing: Mapped[DonationListing] = relationship()
    charity: Mapped[Charity] = relationship()
