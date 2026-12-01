import numpy as np
import pandas as pd
import pytest

from app.ml.forecasting import (
    MIN_HISTORY_DAYS,
    MODELS,
    backtest,
    blend,
    compare_models,
    decaying_weekday_average,
    forecast_demand,
    level_profile,
    moving_average,
    score,
    weekday_average,
)

WEEK = [10, 11, 12, 13, 14, 30, 5]  # Monday to Sunday


def series(values, start="2026-01-05") -> pd.Series:  # a Monday
    return pd.Series(values, index=pd.date_range(start, periods=len(values)), dtype=float)


def after(history: pd.Series, days: int) -> pd.DatetimeIndex:
    return pd.date_range(history.index.max() + pd.Timedelta(days=1), periods=days)


def test_a_clean_weekly_pattern_is_reproduced_exactly():
    history = series(WEEK * 8)

    forecast = forecast_demand(history, after(history, 7))

    assert forecast.model == "weekday_average"
    np.testing.assert_allclose(forecast.daily, WEEK)
    assert forecast.metrics.mae == 0
    assert forecast.history_days == 56


def test_moving_average_is_chosen_when_weekdays_carry_no_signal():
    rng = np.random.default_rng(0)
    history = series(rng.poisson(20, 140))

    assert forecast_demand(history, after(history, 3)).model == "moving_average"


def test_too_little_history_gives_no_forecast():
    history = series([5] * (MIN_HISTORY_DAYS - 1))

    assert forecast_demand(history, after(history, 3)) is None


def test_short_history_forecasts_without_claiming_an_error():
    history = series([5] * MIN_HISTORY_DAYS)

    forecast = forecast_demand(history, after(history, 2))

    assert forecast.metrics is None
    np.testing.assert_allclose(forecast.daily, [5, 5])


def test_backtest_never_shows_a_model_the_period_it_predicts():
    # Demand jumps in the final week. A model that peeked would score well.
    history = series([10] * 35 + [100] * 7)

    metrics = backtest(history, moving_average, folds=1)

    assert metrics.mae == pytest.approx(90)
    assert metrics.bias == pytest.approx(-90)


def test_missing_days_are_not_treated_as_zero_sales():
    history = series([8] * 42)
    history = history[history.index.day_of_week != 2]  # never recorded on Wednesdays

    predictions = weekday_average(history, after(history, 7))

    np.testing.assert_allclose(predictions, 8)


def test_unsorted_history_is_handled():
    history = series(WEEK * 4)

    shuffled = history.sample(frac=1, random_state=0)

    np.testing.assert_allclose(forecast_demand(shuffled, after(history, 7)).daily, WEEK)


def test_score():
    metrics = score(np.array([10, 20]), np.array([13, 16]))

    assert (metrics.mae, metrics.bias, metrics.observations) == (3.5, -0.5, 2)
    assert metrics.rmse == pytest.approx(np.sqrt((9 + 16) / 2))


def test_level_profile_follows_a_change_of_level_that_a_weekday_average_is_slow_to_see():
    history = series(WEEK * 10 + [2 * value for value in WEEK] * 4)

    monday = after(history, 1)

    assert level_profile(history, monday)[0] == pytest.approx(20)
    assert weekday_average(history, monday)[0] == pytest.approx((2 * 10 + 4 * 20) / 6)


def test_level_profile_reproduces_a_clean_pattern():
    history = series(WEEK * 12)

    np.testing.assert_allclose(level_profile(history, after(history, 7)), WEEK)


def test_level_profile_keeps_a_day_that_is_always_zero_at_zero():
    closed_sundays = [10, 11, 12, 13, 14, 30, 0]
    history = series(closed_sundays * 12)

    predictions = level_profile(history, after(history, 7))

    np.testing.assert_allclose(predictions, closed_sundays)


def test_level_profile_without_enough_history_is_the_recent_average():
    history = series([4, 6] * 10)  # twenty days

    np.testing.assert_allclose(level_profile(history, after(history, 3)), 5)


def test_level_profile_of_a_product_that_never_sold_is_zero():
    history = series([0] * 60)

    np.testing.assert_allclose(level_profile(history, after(history, 3)), 0)


def test_decaying_average_weighs_recent_weeks_more_than_old_ones():
    # Mondays: ten weeks of 10 and then two weeks of 30.
    history = series(([10] * 7) * 10 + ([30] * 7) * 2)

    monday = after(history, 1)

    assert weekday_average(history, monday)[0] < decaying_weekday_average(history, monday)[0] < 30


def test_decaying_average_of_a_constant_is_that_constant():
    history = series([7] * 60)

    np.testing.assert_allclose(decaying_weekday_average(history, after(history, 7)), 7)


def test_blend_is_the_mean_of_its_three_parts():
    rng = np.random.default_rng(1)
    history = series(rng.poisson(20, 120))
    dates = after(history, 7)

    expected = np.mean(
        [
            weekday_average(history, dates),
            level_profile(history, dates),
            decaying_weekday_average(history, dates),
        ],
        axis=0,
    )

    np.testing.assert_allclose(blend(history, dates), expected)


@pytest.mark.parametrize("name", list(MODELS))
def test_every_model_gives_one_non_negative_forecast_per_date(name):
    rng = np.random.default_rng(2)
    history = series(rng.poisson(3, 90))
    dates = after(history, 14)

    predictions = MODELS[name](history, dates)

    assert predictions.shape == (14,)
    assert (predictions >= 0).all()


def test_the_models_are_compared_best_first_and_the_best_is_used():
    rng = np.random.default_rng(4)
    history = series(rng.poisson(20, 140) * np.tile([0.5, 0.6, 0.8, 1, 1.3, 1.9, 1.2], 20))

    forecast = forecast_demand(history, after(history, 7))
    errors = [metrics.mae for metrics in forecast.scores.values()]

    assert errors == sorted(errors)
    assert set(forecast.scores) == set(MODELS)
    assert forecast.model == next(iter(forecast.scores))
    assert forecast.metrics == forecast.scores[forecast.model]


def test_a_tie_goes_to_the_model_listed_first():
    history = series([5] * 60)  # every model is exactly right

    forecast = forecast_demand(history, after(history, 3))

    assert {metrics.mae for metrics in forecast.scores.values()} == {0}
    assert list(forecast.scores) == list(MODELS)
    assert forecast.model == "weekday_average"


def test_models_that_cannot_be_backtested_are_not_ranked():
    history = series([5] * MIN_HISTORY_DAYS)

    assert compare_models(history) == {}
    assert forecast_demand(history, after(history, 2)).scores == {}
