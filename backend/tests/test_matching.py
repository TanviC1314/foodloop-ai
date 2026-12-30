from dataclasses import replace
from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

import pytest

from app.models.inventory import ProductCategory, StorageRequirement
from app.services.matching import (
    Blocker,
    History,
    Offer,
    Partner,
    Point,
    assess,
    collection_slots,
    distance_km,
)

LONDON = ZoneInfo("Europe/London")


def at(hour: int, minute: int = 0, day: int = 10) -> datetime:
    return datetime(2026, 1, day, hour, minute, tzinfo=UTC)  # London equals UTC in January


OFFER = Offer(
    category=ProductCategory.BAKERY,
    storage=StorageRequirement.AMBIENT,
    city="Leeds",
    pickup_from=at(12),
    pickup_until=at(20),
)
PARTNER = Partner(
    city="Leeds",
    categories=frozenset({ProductCategory.BAKERY}),
    has_refrigeration=False,
    has_freezer=False,
    collect_from=time(9),
    collect_until=time(17),
    max_collections_per_day=5,
)


def match(offer=OFFER, partner=PARTNER, now=None):
    return assess(offer, partner, now or at(12), LONDON)


def test_a_suitable_partner_is_scored_with_its_parts_and_reasons():
    result = match()

    assert result.eligible
    # Open 12:00-17:00 of an 8 hour window, starting at once, half of full capacity.
    assert [(p.label, p.points) for p in result.score_parts] == [
        ("Collection hours", 22),
        ("Distance unknown", 12),
        ("How soon", 15),
        ("Free capacity", 5),
        ("Follow-through", 5),
        ("Sharing round", 5),
    ]
    assert result.score == 64
    assert (result.first_slot.start, result.first_slot.end) == (at(12), at(17))
    assert result.reasons == (
        "Accepts bakery food",
        "Based in Leeds",
        "Collection hours cover 62% of the pickup window",
        "Takes up to 5 collections a day",
    )


@pytest.mark.parametrize(
    ("offer_changes", "partner_changes", "blocker"),
    [
        ({}, {"city": "York"}, Blocker.CITY),
        ({"category": ProductCategory.DAIRY}, {}, Blocker.CATEGORY),
        ({"storage": StorageRequirement.CHILLED}, {"has_freezer": True}, Blocker.STORAGE),
        ({"storage": StorageRequirement.FROZEN}, {"has_refrigeration": True}, Blocker.STORAGE),
        ({}, {"collect_from": time(6), "collect_until": time(11)}, Blocker.HOURS),
    ],
)
def test_each_hard_requirement_rules_a_partner_out(offer_changes, partner_changes, blocker):
    result = match(replace(OFFER, **offer_changes), replace(PARTNER, **partner_changes))

    assert result.blockers == (blocker,)
    assert (result.eligible, result.score, result.first_slot) == (False, 0, None)


def test_every_blocker_is_reported_together():
    result = match(partner=replace(PARTNER, city="York", categories=frozenset()))
    assert result.blockers == (Blocker.CITY, Blocker.CATEGORY)


def test_city_comparison_ignores_case_and_spacing():
    assert match(partner=replace(PARTNER, city="  LEEDS ")).eligible


def test_suitable_storage_is_mentioned():
    result = match(
        replace(OFFER, storage=StorageRequirement.CHILLED),
        replace(PARTNER, has_refrigeration=True),
    )
    assert "Can keep food chilled" in result.reasons


def test_time_already_passed_does_not_count():
    assert match(now=at(16, 50)).blockers == (Blocker.HOURS,)
    assert match(now=at(16, 45)).eligible


def test_a_later_collector_scores_lower_than_one_who_can_come_now():
    now_able = match()
    later = match(partner=replace(PARTNER, collect_from=time(15), collect_until=time(20)))

    assert later.first_slot.start == at(15)
    assert later.score < now_able.score


def test_capacity_points_stop_growing_at_the_ceiling():
    big = match(partner=replace(PARTNER, max_collections_per_day=100))
    assert parts(big)["Free capacity"] == 10


def test_a_window_over_several_days_uses_each_days_hours():
    slots = collection_slots(at(16), at(10, day=12), time(9), time(17), LONDON)

    assert [(s.start, s.end) for s in slots] == [
        (at(16), at(17)),
        (at(9, day=11), at(17, day=11)),
        (at(9, day=12), at(10, day=12)),
    ]


def test_collection_hours_are_local_and_follow_daylight_saving():
    # In July London is one hour ahead of UTC, so 09:00 local is 08:00 UTC.
    earliest = datetime(2026, 7, 1, 0, 0, tzinfo=UTC)
    latest = datetime(2026, 7, 1, 23, 0, tzinfo=UTC)

    [slot] = collection_slots(earliest, latest, time(9), time(17), LONDON)

    assert (slot.start.hour, slot.end.hour) == (8, 16)


def test_a_very_long_window_is_only_considered_two_weeks_ahead():
    result = match(replace(OFFER, pickup_until=datetime(2028, 1, 1, tzinfo=UTC)))

    assert result.eligible
    assert result.score_parts[0].points == 12  # 8 of every 24 hours, out of 35


# Central Leeds, and points due north of it: one degree of latitude is about 111.2 km.
SHOP = Point(53.8000, -1.5500)


def north(km: float) -> Point:
    return Point(SHOP.latitude + km / 111.195, SHOP.longitude)


def located(km: float, **partner_changes):
    partner = replace(PARTNER, location=north(km), **partner_changes)
    return match(replace(OFFER, location=SHOP), partner)


def test_distance_agrees_with_a_known_journey():
    london, paris = Point(51.5074, -0.1278), Point(48.8566, 2.3522)

    assert distance_km(london, paris) == pytest.approx(344, abs=1)
    assert distance_km(london, london) == 0


def test_distance_is_short_across_the_date_line():
    assert distance_km(Point(0, 179.95), Point(0, -179.95)) == pytest.approx(11.1, abs=0.1)


def test_a_near_neighbour_in_another_town_now_matches():
    result = located(3, city="Pudsey")

    assert result.eligible
    assert result.distance_km == pytest.approx(3, abs=0.01)
    assert "3.0 km apart in a straight line, within the 10 km travel limit" in result.reasons
    assert not any(reason.startswith("Based in") for reason in result.reasons)


def test_the_same_city_name_does_not_excuse_being_too_far():
    assert located(10.5).blockers == (Blocker.DISTANCE,)
    assert located(9.9).eligible
    assert located(10.5, max_travel_km=11).eligible


def test_nearer_scores_higher_and_far_earns_nothing():
    points = [located(km, max_travel_km=50).score_parts[1].points for km in (0, 4, 12, 20, 40)]

    assert points == [25, 20, 10, 0, 0]


@pytest.mark.parametrize("missing", ["shop", "charity"])
def test_without_both_locations_the_city_rule_applies(missing):
    offer = replace(OFFER, location=None if missing == "shop" else SHOP)
    far = replace(PARTNER, location=None if missing == "charity" else north(500))

    result = match(offer, far)
    assert result.eligible
    assert result.distance_km is None
    assert result.score_parts[1].label == "Distance unknown"
    assert match(offer, replace(far, city="York")).blockers == (Blocker.CITY,)


def parts(result) -> dict[str, int]:
    return {part.label: part.points for part in result.score_parts}


def matched(history: History, partner=PARTNER):
    return assess(OFFER, partner, at(12), LONDON, history)


def test_a_charity_at_its_limit_that_day_is_not_a_match():
    result = matched(History(booked={at(12).date(): 5}))

    assert result.blockers == (Blocker.BOOKED,)


def test_a_full_day_is_passed_over_for_a_later_one():
    offer = replace(OFFER, pickup_until=at(20, day=11))

    result = assess(offer, PARTNER, at(12), LONDON, History(booked={at(12).date(): 5}))

    assert result.eligible
    assert result.first_slot.start == at(9, day=11)


def test_bookings_that_day_leave_less_room():
    busy = matched(History(booked={at(12).date(): 3}))

    assert parts(busy)["Free capacity"] == 2
    assert "3 already booked that day" in busy.reasons[-1]


def test_collecting_what_it_accepts_counts_for_and_giving_up_against():
    reliable = matched(History(collected=8))
    unreliable = matched(History(withdrawn=8))

    assert parts(reliable)["Follow-through"] == 9
    assert parts(unreliable)["Follow-through"] == 1
    assert reliable.score > matched(History()).score > unreliable.score


def test_a_charity_given_little_lately_ranks_above_one_given_much():
    assert parts(matched(History(recent=0)))["Sharing round"] == 5
    assert parts(matched(History(recent=25)))["Sharing round"] == 0
