"""Baseline daily demand forecasts, chosen per product by backtest.

`history` is a float Series of quantity sold, indexed by date. It holds only days that were
recorded: a missing day is unknown, not zero. Recorded sales are capped by what was in
stock, so these forecasts estimate sales and can understate demand.
"""

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import pandas as pd

MIN_HISTORY_DAYS = 14
BACKTEST_HORIZON = 7
BACKTEST_FOLDS = 4
RECENT_DAYS = 28
SAME_WEEKDAYS = 6

Model = Callable[[pd.Series, pd.DatetimeIndex], np.ndarray]


def moving_average(history: pd.Series, dates: pd.DatetimeIndex) -> np.ndarray:
    """The mean of the last 28 recorded days, whatever the weekday."""
    return np.full(len(dates), history.tail(RECENT_DAYS).mean())


def weekday_average(history: pd.Series, dates: pd.DatetimeIndex) -> np.ndarray:
    """The mean of the last six recorded occurrences of the same weekday."""
    return _by_weekday(history, dates, SAME_WEEKDAYS, minimum=2)


def seasonal_naive(history: pd.Series, dates: pd.DatetimeIndex) -> np.ndarray:
    """Whatever was sold on the last recorded occurrence of the same weekday."""
    return _by_weekday(history, dates, 1, minimum=1)


def _by_weekday(
    history: pd.Series, dates: pd.DatetimeIndex, count: int, minimum: int
) -> np.ndarray:
    fallback = history.tail(RECENT_DAYS).mean()
    predictions = []
    for day in dates:
        same = history[history.index.day_of_week == day.day_of_week].tail(count)
        predictions.append(same.mean() if len(same) >= minimum else fallback)
    return np.array(predictions, dtype=float)


# Order matters: it breaks ties, and the first is used when no backtest is possible.
MODELS: dict[str, Model] = {
    "weekday_average": weekday_average,
    "moving_average": moving_average,
    "seasonal_naive": seasonal_naive,
}


@dataclass(frozen=True)
class Metrics:
    mae: float
    rmse: float
    bias: float  # mean of (predicted - actual); positive means over-forecasting
    observations: int


@dataclass(frozen=True)
class Forecast:
    model: str
    daily: np.ndarray
    metrics: Metrics | None  # None when history is too short to backtest
    history_days: int


def score(actual: np.ndarray, predicted: np.ndarray) -> Metrics:
    error = np.asarray(predicted, dtype=float) - np.asarray(actual, dtype=float)
    return Metrics(
        mae=float(np.mean(np.abs(error))),
        rmse=float(np.sqrt(np.mean(error**2))),
        bias=float(np.mean(error)),
        observations=len(error),
    )


def backtest(
    history: pd.Series,
    model: Model,
    folds: int = BACKTEST_FOLDS,
    horizon: int = BACKTEST_HORIZON,
    target: pd.Series | None = None,
) -> Metrics | None:
    """Rolling-origin evaluation over the last `folds` periods of `horizon` days.

    Each period is predicted using only the days before it, the way the model is used.
    Predictions are scored against `history`, or against `target` where one is given.
    """
    if history.empty:
        return None
    last = history.index.max()
    actual: list[float] = []
    predicted: list[float] = []
    for fold in range(folds, 0, -1):
        origin = last - pd.Timedelta(days=horizon * fold - 1)
        train = history[history.index < origin]
        test = history[
            (history.index >= origin) & (history.index < origin + pd.Timedelta(days=horizon))
        ]
        if len(train) < MIN_HISTORY_DAYS or test.empty:
            continue
        actual.extend((test if target is None else target[test.index]).to_numpy())
        predicted.extend(model(train, test.index))
    return score(np.array(actual), np.array(predicted)) if actual else None


def choose_model(history: pd.Series) -> tuple[str, Metrics | None]:
    """The model with the lowest backtest MAE on this product's own history."""
    results = {name: backtest(history, model) for name, model in MODELS.items()}
    evaluated = {name: metrics for name, metrics in results.items() if metrics}
    if not evaluated:
        return next(iter(MODELS)), None
    best = min(evaluated, key=lambda name: evaluated[name].mae)
    return best, evaluated[best]


def forecast_demand(history: pd.Series, dates: pd.DatetimeIndex) -> Forecast | None:
    """Forecast each of `dates`, or None if there is too little history to say anything."""
    history = history.sort_index()
    if len(history) < MIN_HISTORY_DAYS:
        return None
    name, metrics = choose_model(history)
    return Forecast(
        model=name,
        daily=MODELS[name](history, dates),
        metrics=metrics,
        history_days=len(history),
    )
