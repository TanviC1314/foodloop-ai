"""Evaluate the forecasting models on SYNTHETIC data and write a Markdown report.

    python -m app.ml.evaluate --out ../docs/model-evaluation.md

Model choice and the reported error use different periods: each product's model is chosen on
four weeks of validation data and then scored on the four weeks after, which it never saw.
"""

import argparse
from datetime import date
from pathlib import Path

import pandas as pd

from app.ml.forecasting import BACKTEST_FOLDS, BACKTEST_HORIZON, MODELS, backtest, score
from app.ml.synthetic import simulate

SEEDS = (1, 2, 3, 4, 5)
START = date(2025, 1, 6)
DAYS = 365
TEST_DAYS = BACKTEST_HORIZON * BACKTEST_FOLDS
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def run() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return (error per model, error of the chosen model, data summary)."""
    model_rows, chosen_rows, frames = [], [], []
    for seed in SEEDS:
        frame = simulate(START, DAYS, seed).days
        frame["date"] = pd.to_datetime(frame["date"])
        frames.append(frame)
        for product, rows in frame.groupby("product_name"):
            rows = rows.set_index("date")
            sales = rows.quantity_sold.astype(float)
            validation = sales.iloc[:-TEST_DAYS]

            validation_mae = {}
            test = {}
            for name, model in MODELS.items():
                validation_mae[name] = backtest(validation, model).mae
                test[name] = backtest(sales, model)
                model_rows.append(
                    {
                        "model": name,
                        "validation_mae": validation_mae[name],
                        "test_mae": test[name].mae,
                        "test_rmse": test[name].rmse,
                        "test_bias": test[name].bias,
                    }
                )

            best = min(validation_mae, key=validation_mae.get)
            tail = rows.iloc[-TEST_DAYS:]
            against_demand = backtest(sales, MODELS[best], target=rows.demand.astype(float))
            chosen_rows.append(
                {
                    "product": product,
                    "chosen": best,
                    "mean_sales": tail.quantity_sold.mean(),
                    "test_mae": test[best].mae,
                    "test_rmse": test[best].rmse,
                    "test_bias": test[best].bias,
                    "demand_mae": against_demand.mae,
                    "demand_bias": against_demand.bias,
                    # The simulator's own expected demand: only random noise is left.
                    "floor_mae": score(tail.demand, tail.expected_demand).mae,
                }
            )

    data = pd.concat(frames)
    summary = data.groupby("product_name").agg(
        mean_demand=("demand", "mean"),
        mean_sold=("quantity_sold", "mean"),
        sold_out_share=("sold_out", "mean"),
        wasted=("wasted", "sum"),
        sold=("quantity_sold", "sum"),
    )
    by_weekday = data.pivot_table(
        index="product_name", columns=data.date.dt.day_of_week, values="quantity_sold"
    )
    summary["busiest"] = [WEEKDAYS[i] for i in by_weekday.idxmax(axis=1)]
    summary["quietest"] = [WEEKDAYS[i] for i in by_weekday.idxmin(axis=1)]
    return pd.DataFrame(model_rows), pd.DataFrame(chosen_rows), summary


def report(models: pd.DataFrame, chosen: pd.DataFrame, summary: pd.DataFrame) -> str:
    lines = [
        "# Model evaluation",
        "",
        "> **All figures come from SYNTHETIC data** produced by `app/ml/synthetic.py`. They show",
        "> that the method works as intended on data with these properties. They are **not**",
        "> evidence of accuracy for any real business.",
        "",
        "Regenerate from `backend/`: `python -m app.ml.evaluate --out ../docs/model-evaluation.md`",
        "",
        "## Data explored",
        "",
        f"{len(SEEDS)} simulated years of {DAYS} days each. Averages per day:",
        "",
        "| Product | Demand | Sold | Days sold out | Waste / (sold + waste) | Busiest | Quietest |",
        "|---|---:|---:|---:|---:|---|---|",
    ]
    for name, row in summary.iterrows():
        waste = row.wasted / (row.sold + row.wasted)
        lines.append(
            f"| {name} | {row.mean_demand:.1f} | {row.mean_sold:.1f} | "
            f"{row.sold_out_share:.0%} | {waste:.0%} | {row.busiest} | {row.quietest} |"
        )

    lines += [
        "",
        "Weekday patterns are strong, so a useful forecast must take the weekday into account.",
        "Sold-out days mean recorded sales sit below true demand.",
        "",
        "## Method",
        "",
        f"- Rolling origin: {BACKTEST_FOLDS} periods of {BACKTEST_HORIZON} days, each predicted "
        "from earlier days only.",
        f"- Validation: the {TEST_DAYS} days before the test period. Test: the last {TEST_DAYS} "
        "days.",
        "- MAE and RMSE are in units per day. Bias is predicted minus actual.",
        "",
        "## Candidate models (mean over products and seeds)",
        "",
        "| Model | Validation MAE | Test MAE | Test RMSE | Test bias |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, row in models.groupby("model").mean().sort_values("test_mae").iterrows():
        lines.append(
            f"| `{name}` | {row.validation_mae:.2f} | {row.test_mae:.2f} | "
            f"{row.test_rmse:.2f} | {row.test_bias:+.2f} |"
        )

    lines += [
        "",
        "## What the application does: choose per product, then score on unseen days",
        "",
        "Against recorded sales, which is all a real shop can measure:",
        "",
        "| Product | Mean daily sales | Test MAE | Test RMSE | Bias |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, row in chosen.groupby("product").mean(numeric_only=True).iterrows():
        lines.append(
            f"| {name} | {row.mean_sales:.1f} | {row.test_mae:.2f} | {row.test_rmse:.2f} | "
            f"{row.test_bias:+.2f} |"
        )

    lines += [
        "",
        "The same forecasts against **true demand**, which only synthetic data reveals:",
        "",
        "| Product | MAE | Bias | Noise floor MAE* |",
        "|---|---:|---:|---:|",
    ]
    for name, row in chosen.groupby("product").mean(numeric_only=True).iterrows():
        lines.append(
            f"| {name} | {row.demand_mae:.2f} | {row.demand_bias:+.2f} | {row.floor_mae:.2f} |"
        )
    counts = chosen.chosen.value_counts()
    lines += [
        "",
        "\\* The error of the simulator's own expected demand: random noise that no forecast can",
        "remove. A negative bias here shows that learning from sell-out days makes forecasts",
        "too low, which in turn can overstate surplus.",
        "",
        "Models chosen across the "
        f"{len(chosen)} product-and-seed cases: "
        + ", ".join(f"`{name}` {count}" for name, count in counts.items())
        + ".",
        "",
        "## Limitations",
        "",
        "- Synthetic data is more regular than real trade and was designed by the same project",
        "  that tests against it.",
        "- Holidays, weather, promotions and price changes are not model inputs.",
        "- Sell-outs hide demand (see the bias above); no correction is applied yet.",
        "- The error shown in the application is the one used to choose the model, so it is",
        "  slightly optimistic. The table above separates the two.",
        "- Gradient-boosted models are not yet compared; that is Phase 2.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, help="write the report here instead of printing it")
    args = parser.parse_args()
    text = report(*run())
    if args.out:
        args.out.write_text(text, encoding="utf-8", newline="\n")
        print(f"Wrote {args.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
