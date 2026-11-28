"""Decide whether a charity can take a listing, how well, and why. No database access.

Hard requirements come first: a charity that fails any of them is not a match, however it
would otherwise score. Matches are then ranked by a points score whose parts are reported,
so that every ranking can be explained.
"""

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

from app.models.inventory import ProductCategory, StorageRequirement

# A shorter overlap than this is not a realistic chance to collect.
MIN_COLLECTION = timedelta(minutes=15)
# Only this much of a long pickup window is considered.
LOOK_AHEAD = timedelta(days=14)

HOURS_POINTS = 60
SOONNESS_POINTS = 25
CAPACITY_POINTS = 15
FULL_CAPACITY = 10  # collections a day that earn all capacity points


class Blocker(StrEnum):
    CITY = "city"
    CATEGORY = "category"
    STORAGE = "storage"
    HOURS = "hours"


@dataclass(frozen=True)
class Offer:
    category: ProductCategory
    storage: StorageRequirement
    city: str
    pickup_from: datetime
    pickup_until: datetime


@dataclass(frozen=True)
class Partner:
    city: str
    categories: frozenset[ProductCategory]
    has_refrigeration: bool
    has_freezer: bool
    collect_from: time  # local time of day
    collect_until: time
    max_collections_per_day: int


@dataclass(frozen=True)
class Slot:
    start: datetime
    end: datetime


@dataclass(frozen=True)
class ScorePart:
    label: str
    points: int
    maximum: int


@dataclass(frozen=True)
class Match:
    blockers: tuple[Blocker, ...]
    score: int
    score_parts: tuple[ScorePart, ...]
    reasons: tuple[str, ...]
    first_slot: Slot | None

    @property
    def eligible(self) -> bool:
        return not self.blockers


def assess(offer: Offer, partner: Partner, now: datetime, zone: ZoneInfo) -> Match:
    """`now`, `pickup_from` and `pickup_until` must be timezone-aware."""
    blockers = []
    if _normalise(offer.city) != _normalise(partner.city):
        blockers.append(Blocker.CITY)
    if offer.category not in partner.categories:
        blockers.append(Blocker.CATEGORY)
    if not _can_store(offer.storage, partner):
        blockers.append(Blocker.STORAGE)
    earliest = max(offer.pickup_from, now)
    latest = min(offer.pickup_until, earliest + LOOK_AHEAD)
    slots = collection_slots(earliest, latest, partner.collect_from, partner.collect_until, zone)
    if not slots:
        blockers.append(Blocker.HOURS)
    if blockers:
        return Match(tuple(blockers), 0, (), (), None)

    window = latest - earliest
    open_share = sum((s.end - s.start for s in slots), timedelta()) / window
    wait_share = (slots[0].start - earliest) / window
    capacity_share = min(partner.max_collections_per_day, FULL_CAPACITY) / FULL_CAPACITY
    parts = (
        ScorePart("Collection hours", round(HOURS_POINTS * open_share), HOURS_POINTS),
        ScorePart("How soon", round(SOONNESS_POINTS * (1 - wait_share)), SOONNESS_POINTS),
        ScorePart("Capacity", round(CAPACITY_POINTS * capacity_share), CAPACITY_POINTS),
    )

    reasons = [
        f"Accepts {offer.category.value.replace('_', ' ')} food",
        f"Based in {partner.city.strip()}",
    ]
    if offer.storage != StorageRequirement.AMBIENT:
        reasons.append(f"Can keep food {offer.storage.value}")
    reasons.append(f"Collection hours cover {open_share:.0%} of the pickup window")
    reasons.append(f"Takes up to {partner.max_collections_per_day} collections a day")
    return Match((), sum(p.points for p in parts), parts, tuple(reasons), slots[0])


def collection_slots(
    earliest: datetime, latest: datetime, opens: time, closes: time, zone: ZoneInfo
) -> list[Slot]:
    """The times within the window that fall inside the partner's daily collection hours."""
    slots = []
    day = earliest.astimezone(zone).date()
    while day <= latest.astimezone(zone).date():
        # Compare in UTC: arithmetic on same-zone datetimes ignores daylight saving changes.
        start = max(datetime.combine(day, opens, zone).astimezone(earliest.tzinfo), earliest)
        end = min(datetime.combine(day, closes, zone).astimezone(earliest.tzinfo), latest)
        if end - start >= MIN_COLLECTION:
            slots.append(Slot(start, end))
        day += timedelta(days=1)
    return slots


def _can_store(storage: StorageRequirement, partner: Partner) -> bool:
    if storage == StorageRequirement.CHILLED:
        return partner.has_refrigeration
    if storage == StorageRequirement.FROZEN:
        return partner.has_freezer
    return True


def _normalise(city: str) -> str:
    return " ".join(city.split()).casefold()
