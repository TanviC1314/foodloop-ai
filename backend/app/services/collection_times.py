"""Suggest when to collect an accepted donation, and say why. No database access.

The suggestions are rules, not predictions: they know the charity's collection hours, its
daily limit and what it has already booked. They know nothing about traffic or travel time.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from app.services.matching import Slot

NOTICE = timedelta(minutes=30)  # to get someone ready and on the way
CLOSING_MARGIN = timedelta(minutes=30)  # arriving later than this risks missing the food
STEP = timedelta(minutes=15)
LONG_SLOT = timedelta(hours=3)  # long enough to be worth offering a second time in it
LIMIT = 3


@dataclass(frozen=True)
class Booking:
    """Another collection the charity has already arranged."""

    at: datetime
    same_shop: bool


@dataclass(frozen=True)
class Suggestion:
    at: datetime
    reason: str


@dataclass(frozen=True)
class Advice:
    suggestions: tuple[Suggestion, ...]
    note: str | None = None  # why there is nothing to suggest


def suggest(
    slots: Sequence[Slot],
    now: datetime,
    bookings: Sequence[Booking],
    max_per_day: int,
    zone: ZoneInfo,
) -> Advice:
    """`slots` are the times both inside the pickup window and the charity's hours."""
    booked = Counter(booking.at.astimezone(zone).date() for booking in bookings)

    def full(moment: datetime) -> bool:
        return booked[moment.astimezone(zone).date()] >= max_per_day

    usable = []  # (slot, the first time in it that can be suggested)
    for slot in slots:
        first = _round_up(max(slot.start, now + NOTICE))
        if first <= slot.end and not full(first):
            usable.append((slot, first))

    found: dict[datetime, str] = {}

    def add(at: datetime, reason: str) -> None:
        found.setdefault(at, reason)

    for booking in sorted(bookings, key=lambda item: item.at):
        inside = any(slot.start <= booking.at <= slot.end for slot in slots)
        if booking.same_shop and inside and booking.at >= now and not full(booking.at):
            add(booking.at, "You are already collecting from this shop then: one trip for both")
            break

    if usable:
        slot, first = usable[0]
        if first > slot.end - CLOSING_MARGIN:
            add(first, "The soonest you could arrive, and close to the last moment")
        else:
            add(first, "The soonest that leaves 30 minutes to get there")

        middle = _round_up(first + (slot.end - first) / 2)
        if slot.end - first >= LONG_SLOT:
            add(middle, "More time to arrange it, still well before the window closes")
        for _, later in usable[1:]:
            add(later, "The first chance on a later day")

    if not found:
        return Advice((), _why_nothing(slots, now, full, max_per_day))
    return Advice(tuple(Suggestion(at, reason) for at, reason in found.items())[:LIMIT])


def _why_nothing(slots: Sequence[Slot], now: datetime, full, max_per_day: int) -> str:
    if slots and all(full(max(slot.start, now)) for slot in slots):
        return f"Every day left is already at your limit of {max_per_day} collections"
    return "Too little time is left inside your collection hours to suggest one"


def _round_up(moment: datetime) -> datetime:
    """To the next quarter hour, so that suggestions are times people would say."""
    step = int(STEP.total_seconds())
    seconds = moment.timestamp()
    rounded = -int(-seconds // step) * step
    return datetime.fromtimestamp(rounded, UTC)
