from datetime import datetime
from enum import StrEnum

from sqlalchemy import ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, UTCDateTime, str_enum
from app.models.user import User


class AuditAction(StrEnum):
    CHARITY_VERIFIED = "charity_verified"
    CHARITY_REJECTED = "charity_rejected"
    # A charity changed what verification rested on, so it must be checked again.
    CHARITY_RESUBMITTED = "charity_resubmitted"
    USER_SUSPENDED = "user_suspended"
    USER_RESTORED = "user_restored"
    LISTING_REMOVED = "listing_removed"
    REPORT_UPHELD = "report_upheld"
    REPORT_DISMISSED = "report_dismissed"


class AuditLog(Base):
    """Append-only record of decisions that change who may do what."""

    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_logs_target_type_target_id", "target_type", "target_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    action: Mapped[AuditAction] = mapped_column(str_enum(AuditAction))
    target_type: Mapped[str] = mapped_column(String(40))
    target_id: Mapped[int]
    # Written in words at the time, so it still reads correctly after names change.
    detail: Mapped[str] = mapped_column(String(600))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)

    actor: Mapped[User] = relationship()
