from datetime import datetime

from app.models.notification import NotificationType
from app.schemas.common import RequestModel, ResponseModel


class NotificationResponse(ResponseModel):
    id: int
    type: NotificationType
    title: str
    body: str
    listing_id: int | None  # None for decisions about the charity itself
    read: bool
    created_at: datetime
    # Only for new matches: False once someone else has it or it has closed.
    still_available: bool | None


class NotificationsResponse(ResponseModel):
    unread_count: int
    notifications: list[NotificationResponse]


class UnreadCountResponse(ResponseModel):
    unread_count: int


class ReadAllRequest(RequestModel):
    up_to_id: int
