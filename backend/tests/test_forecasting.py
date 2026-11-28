import numpy as np
import pandas as pd
import pytest

from app.ml.forecasting import (
    MIN_HISTORY_DAYS,
    backtest,
    forecast_demand,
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
