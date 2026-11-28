"""The calendar date as the shop sees it, which is not necessarily the server's date."""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from app.core.config import get_settings


def today() -> date:
    return local_date(now())


def now() -> datetime:
    return datetime.now(UTC)


def local_date(moment: datetime) -> date:
    """The shop's calendar date at an aware moment in time."""
    return moment.astimezone(zone()).date()


def zone() -> ZoneInfo:
    return ZoneInfo(get_settings().app_timezone)
