"""The calendar date as the shop sees it, which is not necessarily the server's date."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.core.config import get_settings


def today() -> date:
    return datetime.now(ZoneInfo(get_settings().app_timezone)).date()
