"""A gradient-boosted forecaster, for the evaluation report only.

The application does not use it. It exists so that the question "would a machine-learning
model do better than the simple ones?" has a measured answer rather than an assumption. It
needs scikit-learn, which is a development dependency and not part of the application image.

It predicts from the same weekday, the sales 7, 14 and 21 days earlier and the average of the
28 days before those. Those inputs are known for at most the next seven days, so it cannot
forecast further ahead than that.
"""

import numpy as np
import pandas as pd

LAGS = (7, 14, 21)
WARM_UP_DAYS = 28
MAX_HORIZON = 7


def gradient_boosting(history: pd.Series, dates: pd.DatetimeIndex) -> np.ndarray:
    from sklearn.ensemble import HistGradientBoostingRegressor

    if len(dates) > MAX_HORIZON:
        raise ValueError(f"gradient_boosting forecasts at most {MAX_HORIZON} days ahead")
    daily = history.asfreq("D")  # days never recorded stay NaN, which the model accepts

    def features(days: pd.DatetimeIndex) -> pd.DataFrame:
        columns = {"weekday": days.day_of_week}
        for lag in LAGS:
            columns[f"lag_{lag}"] = daily.reindex(days - pd.Timedelta(days=lag)).to_numpy()
        columns["recent_mean"] = [
            daily[: day - pd.Timedelta(days=MAX_HORIZON)].tail(WARM_UP_DAYS).mean() for day in days
        ]
        return pd.DataFrame(columns, index=days)

    days = daily.index[WARM_UP_DAYS:]
    target = daily.reindex(days)
    known = target.notna().to_numpy()
    model = HistGradientBoostingRegressor(
        max_iter=80, learning_rate=0.08, max_depth=3, random_state=0
    )
    model.fit(features(days)[known], target[known])
    return np.maximum(model.predict(features(dates)), 0)
