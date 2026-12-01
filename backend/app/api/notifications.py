"""The signed-in user's notifications, for shops and charities alike."""

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, DbSession
from app.core import clock
from app.models.donation import DonationStatus
from app.models.notification import Notification, NotificationType
from app.schemas.notification import (
    NotificationResponse,
    NotificationsResponse,
    ReadAllRequest,
    UnreadCountResponse,
)
from app.services import notification_service

router = APIRouter(prefix="/notifications", tags=["notifications"])


def _view(notification: Notification) -> NotificationResponse:
    listing = notification.listing
    still_available = None
    if notification.type == NotificationType.NEW_MATCH and listing:
        still_available = (
            listing.status == DonationStatus.AVAILABLE and listing.pickup_until > clock.now()
        )
    return NotificationResponse(
        id=notification.id,
        type=notification.type,
        title=notification.title,
        body=notification.body,
        listing_id=notification.listing_id,
        read=notification.read_at is not None,
        created_at=notification.created_at,
        still_available=still_available,
    )


@router.get("", response_model=NotificationsResponse)
def list_notifications(
    db: DbSession, user: CurrentUser, limit: int = Query(50, ge=1, le=200)
) -> NotificationsResponse:
    """The newest first. `unread_count` covers all of them, not just those returned."""
    return NotificationsResponse(
        unread_count=notification_service.unread_count(db, user),
        notifications=[_view(n) for n in notification_service.list_notifications(db, user, limit)],
    )


@router.get("/unread-count", response_model=UnreadCountResponse)
def unread_count(db: DbSession, user: CurrentUser) -> UnreadCountResponse:
    return UnreadCountResponse(unread_count=notification_service.unread_count(db, user))


@router.post("/read-all", status_code=status.HTTP_204_NO_CONTENT)
def mark_all_read(data: ReadAllRequest, db: DbSession, user: CurrentUser) -> None:
    notification_service.mark_all_read(db, user, data.up_to_id)


@router.post("/{notification_id}/read", status_code=status.HTTP_204_NO_CONTENT)
def mark_read(notification_id: int, db: DbSession, user: CurrentUser) -> None:
    notification_service.mark_read(db, user, notification_id)
