"""Daily demand forecasts from simple, explainable models, chosen per product by backtest.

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
PROFILE_DAYS = 84  # twelve weeks: how long a weekday pattern is learned over
MIN_PROFILE_DAYS = 28
DECAY_WEEKDAYS = 10  # how many past occurrences of a weekday the decaying average looks at
DECAY = 0.7  # each earlier occurrence counts 70% as much as the one after it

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


def level_profile(history: pd.Series, dates: pd.DatetimeIndex) -> np.ndarray:
    """Recent sales level times the weekday pattern of the last twelve weeks.

    The pattern says how busy each weekday is relative to an average day. It is learned over
    a longer window than the level, so the forecast follows a shop that is growing or
    slowing without relearning its weekly rhythm from four noisy weeks.
    """
    window = history.tail(PROFILE_DAYS)
    recent = history.tail(RECENT_DAYS)
    if len(window) < MIN_PROFILE_DAYS or window.mean() <= 0:
        return moving_average(history, dates)
    shape = window.groupby(window.index.day_of_week).mean() / window.mean()
    factors = recent.index.day_of_week.map(shape).to_numpy(dtype=float)
    usable = factors > 0
    if not usable.any():
        return np.zeros(len(dates))
    # Each recent day is scaled by how busy its weekday normally is before averaging.
    level = recent.to_numpy()[usable].sum() / factors[usable].sum()
    return np.array([level * shape.get(day.day_of_week, 1.0) for day in dates], dtype=float)


def decaying_weekday_average(history: pd.Series, dates: pd.DatetimeIndex) -> np.ndarray:
    """Same-weekday average in which older weeks count for less."""
    fallback = history.tail(RECENT_DAYS).mean()
    weights = DECAY ** np.arange(DECAY_WEEKDAYS)  # newest first
    predictions = []
    for day in dates:
        same = history[history.index.day_of_week == day.day_of_week].tail(DECAY_WEEKDAYS)
        if len(same) < 2:
            predictions.append(fallback)
            continue
        predictions.append(np.average(same.to_numpy()[::-1], weights=weights[: len(same)]))
    return np.array(predictions, dtype=float)


def blend(history: pd.Series, dates: pd.DatetimeIndex) -> np.ndarray:
    """The mean of three weekday-aware models, which tends to cancel their separate errors."""
    parts = (weekday_average, level_profile, decaying_weekday_average)
    return np.mean([part(history, dates) for part in parts], axis=0)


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
    "level_profile": level_profile,
    "decaying_weekday_average": decaying_weekday_average,
    "blend": blend,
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
    metrics: Metrics | None  # the chosen model's backtest; None when history is too short
    history_days: int
    scores: dict[str, Metrics]  # every model that could be backtested, best first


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


def compare_models(history: pd.Series) -> dict[str, Metrics]:
    """Backtest every model on this product's own history, best (lowest MAE) first.

    Models that cannot be backtested are left out. Ties (to nine decimals) keep the order of
    `MODELS`.
    """
    results = {name: backtest(history, model) for name, model in MODELS.items()}
    evaluated = {name: metrics for name, metrics in results.items() if metrics}
    return dict(sorted(evaluated.items(), key=lambda item: round(item[1].mae, 9)))


def forecast_demand(history: pd.Series, dates: pd.DatetimeIndex) -> Forecast | None:
    """Forecast each of `dates`, or None if there is too little history to say anything."""
    history = history.sort_index()
    if len(history) < MIN_HISTORY_DAYS:
        return None
    scores = compare_models(history)
    name = next(iter(scores), next(iter(MODELS)))
    return Forecast(
        model=name,
        daily=MODELS[name](history, dates),
        metrics=scores.get(name),
        history_days=len(history),
        scores=scores,
    )
