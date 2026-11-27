from datetime import date
from enum import StrEnum

EXPIRING_SOON_DAYS = 3


class ExpiryStatus(StrEnum):
    EXPIRED = "expired"
    EXPIRING_SOON = "expiring_soon"
    FRESH = "fresh"


def days_to_expiry(expiry_date: date, today: date) -> int:
    return (expiry_date - today).days


def expiry_status(expiry_date: date, today: date) -> ExpiryStatus:
    """Food is still usable on its expiry date and expired from the following day."""
    days = days_to_expiry(expiry_date, today)
    if days < 0:
        return ExpiryStatus.EXPIRED
    if days <= EXPIRING_SOON_DAYS:
        return ExpiryStatus.EXPIRING_SOON
    return ExpiryStatus.FRESH
