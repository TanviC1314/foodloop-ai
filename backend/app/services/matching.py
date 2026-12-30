"""Decide whether a charity can take a listing, how well, and why. No database access.

Hard requirements come first: a charity that fails any of them is not a match, however it
would otherwise score. Matches are then ranked by a points score whose parts are reported,
so that every ranking can be explained.

A charity already at its daily limit on every day it could come is not a match.

Where both sides have saved a location, the straight-line distance between them decides
whether the charity is near enough. Otherwise they must be in the same city.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from math import asin, cos, radians, sin, sqrt
from zoneinfo import ZoneInfo

from app.models.inventory import ProductCategory, StorageRequirement

# A shorter overlap than this is not a realistic chance to collect.
MIN_COLLECTION = timedelta(minutes=15)
# Only this much of a long pickup window is considered.
LOOK_AHEAD = timedelta(days=14)

HOURS_POINTS = 35
DISTANCE_POINTS = 25
SOONNESS_POINTS = 15
CAPACITY_POINTS = 10
FOLLOW_THROUGH_POINTS = 10
SHARE_POINTS = 5
# Neither rewarded nor punished when a distance cannot be worked out.
UNKNOWN_DISTANCE_POINTS = 12
NO_DISTANCE_POINTS_KM = 20  # this far or further earns none
EARTH_RADIUS_KM = 6371.0
FULL_CAPACITY = 10  # free collections that day that earn all capacity points
BUSY_RECENT = 10  # donations in the last month that leave no points for sharing round


class Blocker(StrEnum):
    CITY = "city"
    DISTANCE = "distance"
    CATEGORY = "category"
    STORAGE = "storage"
    HOURS = "hours"
    BOOKED = "booked"  # at its daily limit whenever it could come


@dataclass(frozen=True)
class Point:
    latitude: float
    longitude: float


@dataclass(frozen=True)
class Offer:
    category: ProductCategory
    storage: StorageRequirement
    city: str
    pickup_from: datetime
    pickup_until: datetime
    location: Point | None = None


@dataclass(frozen=True)
class History:
    """What a charity is already doing, and what it has done lately."""

    booked: Mapping[date, int] = field(default_factory=dict)  # collections arranged, per day
    recent: int = 0  # donations taken on in the last 30 days
    collected: int = 0  # of the last 90 days' claims, those it collected
    withdrawn: int = 0  # and those it gave up


NO_HISTORY = History()


@dataclass(frozen=True)
class Partner:
    city: str
    categories: frozenset[ProductCategory]
    has_refrigeration: bool
    has_freezer: bool
    collect_from: time  # local time of day
    collect_until: time
    max_collections_per_day: int
    location: Point | None = None
    max_travel_km: int = 10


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
    distance_km: float | None = None

    @property
    def eligible(self) -> bool:
        return not self.blockers


def assess(
    offer: Offer,
    partner: Partner,
    now: datetime,
    zone: ZoneInfo,
    history: History = NO_HISTORY,
) -> Match:
    """`now`, `pickup_from` and `pickup_until` must be timezone-aware."""
    blockers = []
    distance = None
    if offer.location and partner.location:
        distance = distance_km(offer.location, partner.location)
        if distance > partner.max_travel_km:
            blockers.append(Blocker.DISTANCE)
    elif _normalise(offer.city) != _normalise(partner.city):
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

    def booked_on(slot: Slot) -> int:
        return history.booked.get(slot.start.astimezone(zone).date(), 0)

    free = [slot for slot in slots if booked_on(slot) < partner.max_collections_per_day]
    if slots and not free:
        blockers.append(Blocker.BOOKED)
    slots = free
    if blockers:
        return Match(tuple(blockers), 0, (), (), None)

    window = latest - earliest
    open_share = sum((s.end - s.start for s in slots), timedelta()) / window
    wait_share = (slots[0].start - earliest) / window
    already = booked_on(slots[0])
    capacity_share = min(partner.max_collections_per_day - already, FULL_CAPACITY) / FULL_CAPACITY
    share = max(0.0, 1 - history.recent / BUSY_RECENT)
    # One success and one failure are assumed, so a newcomer starts in the middle.
    follow_through = (history.collected + 1) / (history.collected + history.withdrawn + 2)
    if distance is None:
        proximity = ScorePart("Distance unknown", UNKNOWN_DISTANCE_POINTS, DISTANCE_POINTS)
        where = f"Based in {partner.city.strip()}"
    else:
        near_share = max(0.0, 1 - distance / NO_DISTANCE_POINTS_KM)
        proximity = ScorePart("Distance", round(DISTANCE_POINTS * near_share), DISTANCE_POINTS)
        where = (
            f"{distance:.1f} km apart in a straight line, "
            f"within the {partner.max_travel_km} km travel limit"
        )
    parts = (
        ScorePart("Collection hours", round(HOURS_POINTS * open_share), HOURS_POINTS),
        proximity,
        ScorePart("How soon", round(SOONNESS_POINTS * (1 - wait_share)), SOONNESS_POINTS),
        ScorePart("Free capacity", round(CAPACITY_POINTS * capacity_share), CAPACITY_POINTS),
        ScorePart(
            "Follow-through",
            round(FOLLOW_THROUGH_POINTS * follow_through),
            FOLLOW_THROUGH_POINTS,
        ),
        ScorePart("Sharing round", round(SHARE_POINTS * share), SHARE_POINTS),
    )

    reasons = [
        f"Accepts {offer.category.value.replace('_', ' ')} food",
        where,
    ]
    if offer.storage != StorageRequirement.AMBIENT:
        reasons.append(f"Can keep food {offer.storage.value}")
    reasons.append(f"Collection hours cover {open_share:.0%} of the pickup window")
    capacity = f"Takes up to {partner.max_collections_per_day} collections a day"
    reasons.append(f"{capacity}, {already} already booked that day" if already else capacity)
    score = sum(p.points for p in parts)
    return Match((), score, parts, tuple(reasons), slots[0], distance)


def distance_km(a: Point, b: Point) -> float:
    """Great-circle distance. Roads are longer, sometimes much longer."""
    lat_a, lat_b = radians(a.latitude), radians(b.latitude)
    half_lat = (lat_b - lat_a) / 2
    half_lon = radians(b.longitude - a.longitude) / 2
    chord = sin(half_lat) ** 2 + cos(lat_a) * cos(lat_b) * sin(half_lon) ** 2
    return 2 * EARTH_RADIUS_KM * asin(min(1.0, sqrt(chord)))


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
