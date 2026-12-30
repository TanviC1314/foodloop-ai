"""Daily demand forecasts from simple, explainable models, chosen per product by backtest.

`history` is a float Series of quantity sold, indexed by date. It holds only days that were
recorded: a missing day is unknown, not zero.

Recorded sales are capped by what was in stock. Days known to have sold out are passed as
`sold_out`: demand on them is estimated before a model sees them (`uncensor`), and a
forecast is only faulted on them for being below what was actually sold. Days that sold out
without being marked still pull forecasts down.
"""

import math
from collections.abc import Callable, Collection, Iterator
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

NEARBY_DAYS = 56  # how far either side to look for days like a sold-out one
MIN_NEARBY = 4  # values needed to estimate a sold-out day's demand
MIN_UNCAPPED = 2  # of which at least this many did not sell out
ROUNDS = 20

Model = Callable[[pd.Series, pd.DatetimeIndex], np.ndarray]


def uncensor(history: pd.Series, sold_out: Collection[pd.Timestamp] = ()) -> pd.Series:
    """Replace sales on sold-out days by the demand to expect, given it was at least that.

    Demand on the same weekday within eight weeks is treated as roughly normal. Its mean and
    spread are fitted allowing for the capped days (expectation-maximisation), and each
    sold-out day becomes the mean of the part of that distribution above what was sold. A
    value is never lowered. Where there are too few similar days it is left as recorded.

    Only days present in `history` are used, so a backtest sees nothing from its future.
    """
    capped = history.index.isin(list(sold_out))
    if not capped.any():
        return history
    values = history.to_numpy(dtype=float)
    days = ((history.index - pd.Timestamp("2000-01-03")) // pd.Timedelta(days=1)).to_numpy()
    estimate = values.copy()
    for i in np.flatnonzero(capped):
        near = ((days - days[i]) % 7 == 0) & (np.abs(days - days[i]) <= NEARBY_DAYS)
        if near.sum() < MIN_NEARBY or (~capped[near]).sum() < MIN_UNCAPPED:
            continue
        mean, spread = _fit_capped(values[near], capped[near])
        estimate[i] = max(values[i], _mean_above(values[i], mean, spread)[0])
    return pd.Series(estimate, index=history.index)


def _fit_capped(values: np.ndarray, capped: np.ndarray) -> tuple[float, float]:
    """Mean and standard deviation of a normal sample in which some values are only floors."""

    def floor(mean: float) -> float:
        return max(0.1 * abs(mean), 1e-6)  # relative, so that it suits any unit

    mean = float(values.mean())
    spread = max(float(values.std()), floor(mean))
    for _ in range(ROUNDS):
        first, second = values.copy(), values**2
        for i in np.flatnonzero(capped):
            first[i], second[i] = _mean_above(values[i], mean, spread)
        previous, mean = mean, float(first.mean())
        spread = max(math.sqrt(max(float(second.mean()) - mean**2, 0.0)), floor(mean))
        if abs(mean - previous) < 1e-3 * spread:
            break
    return mean, spread


def _mean_above(limit: float, mean: float, spread: float) -> tuple[float, float]:
    """E[X] and E[X squared] for normal X, given X is at least `limit`."""
    z = (limit - mean) / spread
    tail = 0.5 * math.erfc(z / math.sqrt(2))
    if tail < 1e-12:  # so far out that there is nothing to add
        return limit, limit**2
    hazard = math.exp(-0.5 * z * z) / math.sqrt(2 * math.pi) / tail
    first = mean + spread * hazard
    return first, mean**2 + spread**2 + spread * (limit + mean) * hazard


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
    sold_out: Collection[pd.Timestamp] = (),
) -> Metrics | None:
    """Rolling-origin evaluation over the last `folds` periods of `horizon` days.

    Each period is predicted using only the days before it, the way the model is used.
    Predictions are scored against `history`, or against `target` where one is given.
    """
    periods = list(_periods(history, folds, horizon, sold_out))
    return _evaluate(periods, model, target, sold_out)


def _periods(
    history: pd.Series, folds: int, horizon: int, sold_out: Collection[pd.Timestamp]
) -> Iterator[tuple[pd.Series, pd.Series]]:
    """(what a model may learn from, what it is then tested on) for each period."""
    if history.empty:
        return
    last = history.index.max()
    for fold in range(folds, 0, -1):
        origin = last - pd.Timedelta(days=horizon * fold - 1)
        train = history[history.index < origin]
        test = history[
            (history.index >= origin) & (history.index < origin + pd.Timedelta(days=horizon))
        ]
        if len(train) < MIN_HISTORY_DAYS or test.empty:
            continue
        yield uncensor(train, sold_out), test


def _evaluate(
    periods: list[tuple[pd.Series, pd.Series]],
    model: Model,
    target: pd.Series | None,
    sold_out: Collection[pd.Timestamp],
) -> Metrics | None:
    actual: list[float] = []
    predicted: list[float] = []
    for train, test in periods:
        truth = (test if target is None else target[test.index]).to_numpy()
        forecast = np.asarray(model(train, test.index), dtype=float)
        if target is None:
            # On a sold-out day demand was at least the sales: more than that is no error.
            capped = test.index.isin(list(sold_out))
            forecast = np.where(capped, np.minimum(forecast, truth), forecast)
        actual.extend(truth)
        predicted.extend(forecast)
    return score(np.array(actual), np.array(predicted)) if actual else None


def compare_models(
    history: pd.Series, sold_out: Collection[pd.Timestamp] = ()
) -> dict[str, Metrics]:
    """Backtest every model on this product's own history, best (lowest MAE) first.

    Models that cannot be backtested are left out. Ties (to nine decimals) keep the order of
    `MODELS`.
    """
    periods = list(_periods(history, BACKTEST_FOLDS, BACKTEST_HORIZON, sold_out))
    results = {name: _evaluate(periods, model, None, sold_out) for name, model in MODELS.items()}
    evaluated = {name: metrics for name, metrics in results.items() if metrics}
    return dict(sorted(evaluated.items(), key=lambda item: round(item[1].mae, 9)))


def forecast_demand(
    history: pd.Series,
    dates: pd.DatetimeIndex,
    sold_out: Collection[pd.Timestamp] = (),
) -> Forecast | None:
    """Forecast each of `dates`, or None if there is too little history to say anything."""
    history = history.sort_index()
    if len(history) < MIN_HISTORY_DAYS:
        return None
    scores = compare_models(history, sold_out)
    name = next(iter(scores), next(iter(MODELS)))
    return Forecast(
        model=name,
        daily=MODELS[name](uncensor(history, sold_out), dates),
        metrics=scores.get(name),
        history_days=len(history),
        scores=scores,
    )
