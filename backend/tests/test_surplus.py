from datetime import date, timedelta

import pytest

from app.ml.surplus import (
    Action,
    Batch,
    assess_batches,
    project_leftovers,
    round_down,
    should_order_less,
)

TODAY = date(2026, 3, 10)


def day(offset: int) -> date:
    return TODAY + timedelta(days=offset)


def demand(*per_day: float) -> dict[date, float]:
    return {day(i): quantity for i, quantity in enumerate(per_day)}


def assess(batches, forecast, donatable=True, whole_units=True):
    return assess_batches(batches, forecast, TODAY, donatable=donatable, whole_units=whole_units)


def test_demand_sells_the_earliest_expiry_first():
    later = Batch(1, 10, day(1))
    sooner = Batch(2, 10, day(0))

    leftovers = project_leftovers([later, sooner], demand(6, 7), TODAY)

    # Day 0 sells 6 of the batch expiring today; its other 4 are wasted. Day 1 sells 7.
    assert leftovers == {2: 4, 1: 3}


def test_demand_left_over_from_one_batch_flows_to_the_next():
    batches = [Batch(1, 4, day(0)), Batch(2, 10, day(1))]

    assert project_leftovers(batches, demand(9, 0), TODAY) == {1: 0, 2: 5}


def test_a_batch_is_sellable_on_its_expiry_date_but_not_after():
    batches = [Batch(1, 10, day(1))]

    assert project_leftovers(batches, demand(3, 3, 3), TODAY) == {1: 4}


def test_batches_outside_the_period_or_already_expired_are_not_predicted():
    batches = [Batch(1, 5, day(-1)), Batch(2, 5, day(9))]

    assert project_leftovers(batches, demand(1, 1), TODAY) == {}


def test_an_expired_batch_absorbs_no_demand():
    batches = [Batch(1, 5, day(-1)), Batch(2, 5, day(0))]

    assert project_leftovers(batches, demand(5), TODAY) == {2: 0}


@pytest.mark.parametrize(
    ("quantity", "whole", "expected"),
    [(5.9, True, 5), (5.9999999, True, 6), (0.4, True, 0), (2.38, False, 2.3)],
)
def test_surplus_is_rounded_down(quantity, whole, expected):
    assert round_down(quantity, whole) == expected


@pytest.mark.parametrize(
    ("expires_in", "donatable", "action"),
    [
        (0, True, Action.DONATE),
        (2, True, Action.DONATE),
        (3, True, Action.MARKDOWN),
        (0, False, Action.MARKDOWN),
    ],
)
def test_action_depends_on_time_left_and_whether_it_can_be_donated(expires_in, donatable, action):
    [outlook] = assess([Batch(1, 20, day(expires_in))], demand(*[2] * 7), donatable=donatable)

    assert outlook.action == action
    assert f"About {20 - 2 * (expires_in + 1)} of 20" in outlook.reason


def test_stock_that_should_sell_needs_no_action():
    [outlook] = assess([Batch(1, 5, day(1))], demand(10, 10))

    assert (outlook.surplus, outlook.action) == (0, Action.NONE)


def test_expired_stock_is_never_recommended_for_donation():
    [outlook] = assess([Batch(1, 5, day(-1))], demand(0))

    assert (outlook.action, outlook.surplus) == (Action.REMOVE, None)
    assert "Do not sell or donate" in outlook.reason


def test_without_a_forecast_no_surplus_is_claimed():
    urgent, later = assess([Batch(1, 5, day(1)), Batch(2, 5, day(10))], None)

    assert (urgent.surplus, urgent.action) == (None, Action.REVIEW)
    assert "tomorrow" in urgent.reason
    assert (later.surplus, later.action) == (None, Action.NONE)


@pytest.mark.parametrize(("sales", "expected"), [(8, True), (9, False)])
def test_ordering_less_is_suggested_from_a_fifth_unsold(sales, expected):
    assert should_order_less(assess([Batch(1, 10, day(0))], demand(sales))) is expected


def test_large_and_fractional_quantities_read_naturally():
    [outlook] = assess([Batch(1, 1234567.5, day(0))], demand(0), whole_units=False)

    assert "About 1234567.5 of 1234567.5 are" in outlook.reason
