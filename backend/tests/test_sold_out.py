"""Days on which stock ran out: recording them, and allowing for them when forecasting."""

from datetime import timedelta

import numpy as np
import pandas as pd
import pytest

from app.core import clock
from app.ml.forecasting import MODELS, backtest, forecast_demand, uncensor
from app.services.sales_csv import parse_sales_csv

START = pd.Timestamp("2026-01-05")  # a Monday


def series(values) -> pd.Series:
    return pd.Series(values, index=pd.date_range(START, periods=len(values)), dtype=float)


def weeks(count: int) -> list[float]:
    """Demand of about ten a day, a little different each week."""
    return [float(10 + (week % 3) - 1) for week in range(count) for _ in range(7)]


def test_nothing_changes_when_no_day_is_marked():
    history = series(weeks(8))

    assert uncensor(history) is history


def test_a_sold_out_day_is_raised_and_never_lowered():
    values = weeks(10)
    values[35] = 10  # ran out at about the usual level
    values[42] = 30  # ran out far above it
    history = series(values)
    marked = history.index[[35, 42]]

    estimate = uncensor(history, marked)

    assert estimate.iloc[35] > 10
    assert estimate.iloc[42] >= 30
    others = ~history.index.isin(marked)
    assert (estimate[others] == history[others]).all()


def test_the_estimate_does_not_depend_on_the_unit():
    values = weeks(10)
    values[35] = 10
    units = series(values)
    marked = units.index[[35]]

    grams = uncensor(units * 1000, marked)

    assert grams.iloc[35] == pytest.approx(uncensor(units, marked).iloc[35] * 1000, rel=1e-6)


def test_too_few_similar_days_leaves_the_value():
    history = series(weeks(3))

    assert uncensor(history, history.index[[7]]).iloc[7] == history.iloc[7]


def test_a_day_with_nothing_to_sell_is_filled_from_similar_days():
    values = weeks(10)
    values[35] = 0
    history = series(values)

    assert uncensor(history, history.index[[35]]).iloc[35] == pytest.approx(10, abs=2)


def test_forecasting_more_than_was_sold_on_a_sold_out_day_is_not_an_error():
    values = [10.0] * 28 + [4.0] * 7
    history = series(values)
    last_week = history.index[-7:]

    plain = backtest(history, MODELS["moving_average"], folds=1)
    marked = backtest(history, MODELS["moving_average"], folds=1, sold_out=last_week)

    assert plain.mae == pytest.approx(6)
    assert marked.mae == 0


def test_marking_sold_out_days_raises_the_forecast():
    rng = np.random.default_rng(1)
    demand = rng.poisson(20, size=140)
    history = series(np.minimum(demand, 20))
    sold_out = history.index[demand >= 20]
    dates = pd.date_range(history.index[-1] + pd.Timedelta(days=1), periods=7)

    plain = forecast_demand(history, dates).daily.mean()
    marked = forecast_demand(history, dates, sold_out).daily.mean()

    assert plain < 19.5
    assert marked > plain + 0.5


@pytest.mark.parametrize(("text", "expected"), [("yes", True), ("No", False), ("", False)])
def test_the_csv_column_is_read(text, expected):
    content = f"date,product_name,quantity_sold,sold_out\n2026-01-05,Loaf,4,{text}".encode()

    parsed = parse_sales_csv(content, {"loaf": 1}, clock.today())

    assert parsed.issues == []
    assert parsed.rows[0].sold_out is expected
    assert parsed.ignored_columns == []


def test_an_unclear_value_is_rejected():
    content = b"date,product_name,quantity_sold,sold_out\n2026-01-05,Loaf,4,maybe"

    parsed = parse_sales_csv(content, {"loaf": 1}, clock.today())

    assert parsed.rows == []
    assert "sold_out must be yes or no" in parsed.issues[0].message


def test_a_day_can_be_marked_after_import(client, owner_with_business):
    owner = owner_with_business()
    other = owner_with_business("other@example.com")
    client.post(
        "/api/v1/products",
        headers=owner,
        json={"name": "Loaf", "category": "bakery", "unit": "unit", "unit_price": "3"},
    )
    days = [clock.today() - timedelta(days=offset) for offset in range(1, 36)]
    content = "\n".join(["date,product_name,quantity_sold", *(f"{d},Loaf,8" for d in days)])
    client.post(
        "/api/v1/sales/imports",
        headers=owner,
        files={"file": ("sales.csv", content.encode(), "text/csv")},
    )
    sale = client.get("/api/v1/sales", headers=owner).json()[0]
    assert sale["sold_out"] is False
    url = f"/api/v1/sales/{sale['id']}"

    assert client.patch(url, headers=other, json={"sold_out": True}).status_code == 404
    assert client.patch(url, headers=owner, json={}).status_code == 422
    changed = client.patch(url, headers=owner, json={"sold_out": True})

    assert changed.status_code == 200 and changed.json()["sold_out"] is True
    run = client.post("/api/v1/forecasts", headers=owner, json={"horizon_days": 7}).json()
    assert any("marked sold out" in note for note in run["products"][0]["notes"])
