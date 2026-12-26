from datetime import datetime
from enum import StrEnum

from sqlalchemy import ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, UTCDateTime, str_enum
from app.models.donation import DonationListing


class NotificationType(StrEnum):
    NEW_MATCH = "new_match"
    DONATION_ACCEPTED = "donation_accepted"
    COLLECTION_SCHEDULED = "collection_scheduled"
    COLLECTION_REMINDER = "collection_reminder"
    CLAIM_WITHDRAWN = "claim_withdrawn"  # the charity gave a donation up
    DONATION_CANCELLED = "donation_cancelled"  # the business cancelled it
    CHARITY_VERIFIED = "charity_verified"  # these two concern no listing
    CHARITY_REJECTED = "charity_rejected"
    LISTING_REMOVED = "listing_removed"  # an administrator took a shop's listing down
    REPORT_DECIDED = "report_decided"


class Notification(Base):
    """A message to one user. The wording is fixed when it is written."""

    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_id_read_at", "user_id", "read_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    listing_id: Mapped[int | None] = mapped_column(
        ForeignKey("donation_listings.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[NotificationType] = mapped_column(str_enum(NotificationType))
    title: Mapped[str] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(String(1000))
    read_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)

    listing: Mapped[DonationListing | None] = relationship()
