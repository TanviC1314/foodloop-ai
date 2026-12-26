"""The append-only record of who decided what."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.models.audit import AuditAction, AuditLog
from app.models.user import User


def record(
    db: Session,
    actor: User,
    action: AuditAction,
    target_type: str,
    target_id: int,
    detail: str,
) -> None:
    """Add an entry in the caller's transaction, so there is never a change without one."""
    db.add(
        AuditLog(
            actor_id=actor.id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            detail=detail[:600],
            created_at=clock.now(),
        )
    )


def list_log(db: Session, limit: int) -> list[AuditLog]:
    return list(db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)))
