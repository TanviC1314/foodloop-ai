"""SYNTHETIC data for development and testing. It describes no real business.

A small shop is simulated day by day. Each morning it orders towards a target level, sells
the oldest stock first and discards what reaches its expiry date. Demand has a weekday
pattern, a yearly season, a slowly drifting level, occasional busy days and random noise.

Recorded sales are capped by stock, as in a real shop: on a sold-out day the true demand is
higher than the sales show. The true values are kept so that this effect can be measured.

    python -m app.ml.synthetic --days 180 --out synthetic_sales.csv \\
        --stock-out synthetic_stock.csv
"""

import argparse
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class ProductProfile:
    name: str
    base_demand: float
    weekday_factors: tuple[float, ...]  # Monday to Sunday
    shelf_life_days: int
    unit_price: float
    season_amplitude: float = 0.1
    category: str = "bakery"
    storage: str = "ambient"


DEFAULT_PROFILES = (
    ProductProfile("Butter croissant", 24, (0.8, 0.8, 0.9, 1.0, 1.2, 1.6, 1.3), 1, 2.50),
    ProductProfile("Sourdough loaf", 12, (0.7, 0.8, 0.9, 1.0, 1.2, 1.7, 1.1), 2, 4.80),
    ProductProfile(
        "Chicken sandwich",
        18,
        (1.0, 1.1, 1.1, 1.2, 1.1, 0.6, 0.4),
        1,
        4.20,
        0.15,
        "prepared_meals",
        "chilled",
    ),
    ProductProfile(
        "Greek yoghurt",
        9,
        (1.1, 1.0, 1.0, 0.9, 1.0, 1.1, 0.9),
        10,
        1.40,
        0.2,
        "dairy",
        "chilled",
    ),
)

BUSY_DAY_CHANCE = 0.03
SAFETY_STOCK = 1.15


@dataclass(frozen=True)
class StockLot:
    product_name: str
    quantity: int
    received_date: date
    expiry_date: date


@dataclass(frozen=True)
class Simulation:
    # One row per product per day: date, product_name, expected_demand, demand,
    # quantity_sold, wasted, sold_out, unit_price.
    days: pd.DataFrame
    # Unexpired stock left after the last simulated day.
    closing_stock: list[StockLot]
    # What the shop would receive on the following morning.
    next_delivery: list[StockLot]


def simulate(
    start: date,
    days: int,
    seed: int = 42,
    profiles: tuple[ProductProfile, ...] = DEFAULT_PROFILES,
) -> Simulation:
    """The same arguments always produce the same data."""
    rng = np.random.default_rng(seed)
    rows: list[dict] = []
    closing: list[StockLot] = []
    delivery: list[StockLot] = []

    for profile in profiles:
        shelf = timedelta(days=profile.shelf_life_days - 1)
        lots: list[list] = []  # [expiry_date, quantity], oldest first
        drift = 0.0
        cover_days = min(profile.shelf_life_days, 3) if profile.shelf_life_days > 3 else 1
        for offset in range(days):
            day = start + timedelta(days=offset)

            order = _order(profile, day, cover_days, sum(q for _, q in lots))
            if order:
                lots.append([day + shelf, order])

            drift = 0.97 * drift + rng.normal(0, 0.03)
            season = 1 + profile.season_amplitude * np.sin(
                2 * np.pi * day.timetuple().tm_yday / 365.25
            )
            expected = (
                profile.base_demand
                * profile.weekday_factors[day.weekday()]
                * season
                * np.exp(drift)
            )
            busy = 1.4 if rng.random() < BUSY_DAY_CHANCE else 1.0
            # Gamma-Poisson: counts that vary more than a plain Poisson process.
            demand = int(rng.poisson(rng.gamma(shape=30, scale=expected * busy / 30)))

            remaining = demand
            for lot in lots:
                taken = min(lot[1], remaining)
                lot[1] -= taken
                remaining -= taken
            sold = demand - remaining
            wasted = sum(quantity for expiry, quantity in lots if expiry <= day)
            lots = [lot for lot in lots if lot[0] > day and lot[1] > 0]

            rows.append(
                {
                    "date": day,
                    "product_name": profile.name,
                    "expected_demand": float(expected),
                    "demand": demand,
                    "quantity_sold": sold,
                    "wasted": wasted,
                    "sold_out": remaining > 0,
                    "unit_price": profile.unit_price,
                }
            )
        closing += [
            StockLot(profile.name, quantity, expiry - shelf, expiry) for expiry, quantity in lots
        ]
        following = start + timedelta(days=days)
        order = _order(profile, following, cover_days, sum(q for _, q in lots))
        if order:
            delivery.append(StockLot(profile.name, order, following, following + shelf))

    return Simulation(pd.DataFrame(rows), closing, delivery)


def _order(profile: ProductProfile, day: date, cover_days: int, on_hand: int) -> int:
    """The shop orders from its usual weekday pattern; it cannot see drift or noise."""
    usual = sum(
        profile.base_demand * profile.weekday_factors[(day.weekday() + i) % 7]
        for i in range(cover_days)
    )
    return max(0, round(usual * SAFETY_STOCK) - on_hand)


def write_sales_csv(simulation: Simulation, path: Path) -> None:
    """Write only what a shop would know, in the application's import format."""
    columns = ["date", "product_name", "quantity_sold", "unit_price", "sold_out"]
    frame = simulation.days.sort_values(["date", "product_name"]).copy()
    frame["sold_out"] = frame["sold_out"].map({True: "yes", False: "no"})
    frame[columns].to_csv(path, index=False, float_format="%.2f", lineterminator="\n")


def write_stock_csv(
    simulation: Simulation,
    path: Path,
    profiles: tuple[ProductProfile, ...] = DEFAULT_PROFILES,
) -> None:
    """The stock on the shelf the morning after the data ends, in the import format."""
    by_name = {profile.name: profile for profile in profiles}
    rows = [
        {
            "product_name": lot.product_name,
            "quantity": lot.quantity,
            "received_date": lot.received_date,
            "expiry_date": lot.expiry_date,
            "category": by_name[lot.product_name].category,
            "unit": "unit",
            "unit_price": f"{by_name[lot.product_name].unit_price:.2f}",
            "storage": by_name[lot.product_name].storage,
        }
        for lot in simulation.closing_stock + simulation.next_delivery
    ]
    pd.DataFrame(rows).to_csv(path, index=False, lineterminator="\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate SYNTHETIC sales data.")
    parser.add_argument("--days", type=int, default=180, help="days of history (default 180)")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path, default=Path("synthetic_sales.csv"))
    parser.add_argument("--stock-out", type=Path, help="also write today's stock here")
    args = parser.parse_args()
    if not 1 <= args.days <= 3650:
        parser.error("--days must be between 1 and 3650")

    today = date.today()
    simulation = simulate(today - timedelta(days=args.days), args.days, args.seed)
    write_sales_csv(simulation, args.out)

    print(f"SYNTHETIC data. Wrote {len(simulation.days)} rows, ending yesterday, to {args.out}")
    if args.stock_out:
        write_stock_csv(simulation, args.stock_out)
        print(f"Wrote matching SYNTHETIC stock for today to {args.stock_out}")


if __name__ == "__main__":
    main()
