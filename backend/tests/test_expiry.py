from datetime import date, timedelta

import pytest

from app.services.expiry import ExpiryStatus, days_to_expiry, expiry_status

TODAY = date(2026, 3, 10)


@pytest.mark.parametrize(
    ("offset", "expected"),
    [
        (-1, ExpiryStatus.EXPIRED),
        (0, ExpiryStatus.EXPIRING_SOON),
        (3, ExpiryStatus.EXPIRING_SOON),
        (4, ExpiryStatus.FRESH),
    ],
)
def test_expiry_status_boundaries(offset, expected):
    expiry = TODAY + timedelta(days=offset)
    assert expiry_status(expiry, TODAY) == expected
    assert days_to_expiry(expiry, TODAY) == offset
