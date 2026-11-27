from datetime import UTC, datetime

import pytest

from app.core import clock
from app.core.config import Settings


class _FrozenDatetime(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 3, 10, 20, 0, tzinfo=UTC).astimezone(tz)


@pytest.mark.parametrize(("zone", "day"), [("UTC", 10), ("Asia/Kolkata", 11)])
def test_today_follows_the_configured_timezone(monkeypatch, zone, day):
    settings = Settings(
        database_url="sqlite://", jwt_secret="x" * 32, app_timezone=zone, _env_file=None
    )
    monkeypatch.setattr(clock, "get_settings", lambda: settings)
    monkeypatch.setattr(clock, "datetime", _FrozenDatetime)

    assert clock.today().day == day


def test_unknown_timezone_is_rejected_at_startup():
    with pytest.raises(ValueError, match="Unknown timezone"):
        Settings(
            database_url="sqlite://",
            jwt_secret="x" * 32,
            app_timezone="Mars/Olympus",
            _env_file=None,
        )
