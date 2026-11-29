from datetime import date, timedelta

import pandas as pd

from app.core.errors import BusinessRuleError
from app.ml.synthetic import (
    DEFAULT_PROFILES,
    simulate,
    write_sales_csv,
    write_stock_csv,
)
from app.services.sales_csv import parse_sales_csv
from app.services.stock_csv import parse_stock_csv

START = date(2025, 1, 6)  # a Monday


def test_same_seed_gives_the_same_data_and_another_seed_does_not():
    first = simulate(START, 60, seed=1)

    pd.testing.assert_frame_equal(first.days, simulate(START, 60, seed=1).days)
    assert not first.days.equals(simulate(START, 60, seed=2).days)


def test_sales_never_exceed_demand_and_shortfalls_are_flagged():
    days = simulate(START, 365).days

    assert (days.quantity_sold <= days.demand).all()
    assert (days.sold_out == (days.quantity_sold < days.demand)).all()
    assert days.sold_out.any()
    assert days.wasted.sum() > 0


def test_closing_stock_has_not_expired():
    simulation = simulate(START, 30)
    last_day = simulation.days.date.max()

    assert simulation.closing_stock
    assert all(lot.expiry_date > last_day and lot.quantity > 0 for lot in simulation.closing_stock)


def test_weekday_pattern_is_visible_in_the_data():
    days = simulate(START, 365).days
    sandwiches = days[days.product_name == "Chicken sandwich"]
    by_weekday = sandwiches.groupby(pd.to_datetime(sandwiches.date).dt.day_of_week).demand.mean()

    assert by_weekday[3] > 2 * by_weekday[6]  # Thursday far busier than Sunday


def test_written_file_is_accepted_by_the_importer(tmp_path):
    path = tmp_path / "synthetic.csv"
    write_sales_csv(simulate(START, 14), path)
    products = {profile.name.lower(): i for i, profile in enumerate(DEFAULT_PROFILES)}

    try:
        parsed = parse_sales_csv(path.read_bytes(), products, date(2025, 2, 1))
    except BusinessRuleError as error:
        raise AssertionError(error.message) from error

    assert parsed.issues == []
    assert len(parsed.rows) == 14 * len(DEFAULT_PROFILES)


def test_written_stock_is_current_and_accepted_by_the_importer(tmp_path):
    path = tmp_path / "synthetic_stock.csv"
    simulation = simulate(START, 30)
    today = START + timedelta(days=30)
    write_stock_csv(simulation, path)

    parsed = parse_stock_csv(path.read_bytes(), {}, today)

    assert parsed.issues == []
    assert set(parsed.new_products) == {profile.name.lower() for profile in DEFAULT_PROFILES}
    assert all(row.expiry_date >= today for row in parsed.rows)
    assert any(row.received_date == today for row in parsed.rows)
