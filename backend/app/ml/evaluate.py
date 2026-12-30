"""Evaluate the forecasting models on SYNTHETIC data and write a Markdown report.

    python -m app.ml.evaluate --out ../docs/model-evaluation.md
    python -m app.ml.evaluate --with-gradient-boosting --out ../docs/model-evaluation.md

Choosing a model and scoring it use different days. Each series is split in two: the model is
chosen exactly as the application does, from backtests on the earlier days, and then scored
on the last twelve weeks, which it never saw.
"""

import argparse
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from app.ml.forecasting import (
    BACKTEST_FOLDS,
    BACKTEST_HORIZON,
    MODELS,
    Model,
    backtest,
    compare_models,
    score,
)
from app.ml.synthetic import simulate

SEEDS = tuple(range(1, 11))
START = date(2025, 1, 6)
DAYS = 365
TEST_FOLDS = 12
TEST_DAYS = BACKTEST_HORIZON * TEST_FOLDS
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
REFERENCE = "weekday_average"
# What the application chose among before the newer models were added.
ORIGINAL = ("weekday_average", "moving_average", "seasonal_naive")
GRADIENT_BOOSTING = "gradient_boosting"


def _models(with_gradient_boosting: bool) -> dict[str, Model]:
    models = dict(MODELS)
    if with_gradient_boosting:
        from app.ml.experimental import gradient_boosting

        models[GRADIENT_BOOSTING] = gradient_boosting
    return models


def run(with_gradient_boosting: bool = False) -> dict[str, pd.DataFrame]:
    """Error of every model on every series, how the application's choice did, and a summary
    of the simulated data."""
    models = _models(with_gradient_boosting)
    model_rows, chosen_rows, frames = [], [], []
    for seed in SEEDS:
        frame = simulate(START, DAYS, seed).days
        frame["date"] = pd.to_datetime(frame["date"])
        frames.append(frame)
        for product, rows in frame.groupby("product_name"):
            rows = rows.set_index("date")
            sales = rows.quantity_sold.astype(float)
            demand = rows.demand.astype(float)
            validation = sales.iloc[:-TEST_DAYS]

            test = {}
            for name, model in models.items():
                test[name] = backtest(sales, model, folds=TEST_FOLDS)
                validation_metrics = backtest(validation, model)
                model_rows.append(
                    {
                        "seed": seed,
                        "product": product,
                        "model": name,
                        "validation_mae": validation_metrics.mae,
                        "test_mae": test[name].mae,
                        "test_rmse": test[name].rmse,
                        "test_bias": test[name].bias,
                    }
                )

            # Exactly as in the application: the best backtest on earlier days wins.
            ranked = list(compare_models(validation))
            chosen = ranked[0]
            original = next(name for name in ranked if name in ORIGINAL)
            against_demand = backtest(sales, MODELS[chosen], folds=TEST_FOLDS, target=demand)
            # Again with the sold-out days marked, choosing and predicting as the app would.
            sold_out = rows.index[rows.sold_out]
            chosen_marked = next(iter(compare_models(validation, sold_out)))
            marked = backtest(
                sales,
                MODELS[chosen_marked],
                folds=TEST_FOLDS,
                target=demand,
                sold_out=sold_out,
            )
            tail = rows.iloc[-TEST_DAYS:]
            chosen_rows.append(
                {
                    "seed": seed,
                    "product": product,
                    "chosen": chosen,
                    "mean_sales": tail.quantity_sold.mean(),
                    "chosen_mae": test[chosen].mae,
                    "chosen_rmse": test[chosen].rmse,
                    "chosen_bias": test[chosen].bias,
                    "original_mae": test[original].mae,
                    "demand_mae": against_demand.mae,
                    "demand_bias": against_demand.bias,
                    "marked_mae": marked.mae,
                    "marked_bias": marked.bias,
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
    return {
        "models": pd.DataFrame(model_rows),
        "chosen": pd.DataFrame(chosen_rows),
        "summary": summary,
    }


def paired_difference(candidate: pd.Series, reference: pd.Series) -> tuple[float, float, float]:
    """Mean and standard error of (candidate - reference) over the same series, and the
    share of series where the candidate had the lower error."""
    difference = (candidate - reference).dropna()
    standard_error = difference.std(ddof=1) / np.sqrt(len(difference))
    return float(difference.mean()), float(standard_error), float((difference < 0).mean())


def report(results: dict[str, pd.DataFrame]) -> str:
    models, chosen, summary = results["models"], results["chosen"], results["summary"]
    series_count = len(chosen)
    lines = [
        "# Model evaluation",
        "",
        "> **All figures come from SYNTHETIC data** produced by `app/ml/synthetic.py`. They show",
        "> how the methods compare on data with these properties. They are **not** evidence of",
        "> accuracy for any real business.",
        "",
        "Regenerate from `backend/`: `python -m app.ml.evaluate --with-gradient-boosting "
        "--out ../docs/model-evaluation.md` (the flag needs scikit-learn from "
        "`requirements-dev.txt`).",
        "",
        "## Data explored",
        "",
        f"{len(SEEDS)} simulated years of {DAYS} days each, four products: {series_count} series. "
        "Averages per day:",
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
        "Sold-out days mean recorded sales sit below true demand. The simulator also lets the",
        "average level drift over the year, which rewards models that follow recent sales.",
        "",
        "## Method",
        "",
        f"- Each series is split. The **last {TEST_DAYS} days** (twelve weeks) are the test",
        "  period. Everything earlier is validation.",
        f"- Rolling origin: a model predicts each {BACKTEST_HORIZON}-day period using only the",
        "  days before it.",
        f"- **Choosing**, as in the application: backtest every model on the last {BACKTEST_FOLDS}",
        f"  periods ({BACKTEST_FOLDS * BACKTEST_HORIZON} days) of the validation days; the lowest "
        "MAE wins.",
        f"- **Scoring**: the chosen model is run over the {TEST_FOLDS} test periods.",
        "- MAE and RMSE are in units per day. Bias is predicted minus actual.",
        "- *Versus weekday average* is the paired difference in test MAE over the same series,",
        "  with its standard error. A difference of less than about two standard errors is",
        "  indistinguishable from chance.",
        "",
        "## Each model on its own (mean over all series)",
        "",
        "| Model | Validation MAE | Test MAE | Test RMSE | Test bias | Versus weekday average | "
        "Better in |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    reference = models[models.model == REFERENCE].set_index(["seed", "product"]).test_mae
    for name, group in sorted(models.groupby("model"), key=lambda item: item[1].test_mae.mean()):
        row = group.mean(numeric_only=True)
        if name == REFERENCE:
            versus, better = "reference", "-"
        else:
            mean, error, share = paired_difference(
                group.set_index(["seed", "product"]).test_mae, reference
            )
            versus, better = f"{mean:+.2f} ± {error:.2f}", f"{share:.0%}"
        lines.append(
            f"| `{name}` | {row.validation_mae:.2f} | {row.test_mae:.2f} | {row.test_rmse:.2f} | "
            f"{row.test_bias:+.2f} | {versus} | {better} |"
        )

    original, now = chosen.original_mae, chosen.chosen_mae
    mean, error, share = paired_difference(now, original)
    lines += [
        "",
        "## What the application does: choose per product, then score on unseen days",
        "",
        "| Way of choosing | Test MAE |",
        "|---|---:|",
        f"| Before: best of the original three (`{'`, `'.join(ORIGINAL)}`) | "
        f"{original.mean():.2f} |",
        f"| Now: best of all {len(MODELS)} | {now.mean():.2f} |",
        "",
        f"Now against before: {mean:+.2f} ± {error:.2f} MAE (better in {share:.0%} of "
        f"{series_count} series).",
        "",
        "Against recorded sales, which is all a real shop can measure:",
        "",
        "| Product | Mean daily sales | Test MAE | Test RMSE | Bias |",
        "|---|---:|---:|---:|---:|",
    ]
    by_product = chosen.groupby("product").mean(numeric_only=True)
    for name, row in by_product.iterrows():
        lines.append(
            f"| {name} | {row.mean_sales:.1f} | {row.chosen_mae:.2f} | {row.chosen_rmse:.2f} | "
            f"{row.chosen_bias:+.2f} |"
        )

    lines += [
        "",
        "The same forecasts against **true demand**, which only synthetic data reveals:",
        "",
        "| Product | MAE | Bias | Noise floor MAE* |",
        "|---|---:|---:|---:|",
    ]
    for name, row in by_product.iterrows():
        lines.append(
            f"| {name} | {row.demand_mae:.2f} | {row.demand_bias:+.2f} | {row.floor_mae:.2f} |"
        )
    counts = chosen.chosen.value_counts()
    lines += [
        "",
        "\\* The error of the simulator's own expected demand: random noise that no forecast can",
        "remove. The forecasts are already close to it. The remaining gap is mostly the negative",
        "bias: learning from sell-out days makes forecasts too low, which in turn can overstate",
        "surplus. Marking the sold-out days corrects part of this.",
        "",
        "## Marking sold-out days",
        "",
        "The application lets a shop mark the days a product ran out. Demand on those days is",
        "then estimated, as the demand to expect given it was at least what sold, before any",
        "model sees them. Both columns are against **true demand** on the test days; the second",
        "also chooses the model with the marks.",
        "",
        "| Product | MAE unmarked | MAE marked | Bias unmarked | Bias marked |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, row in by_product.iterrows():
        lines.append(
            f"| {name} | {row.demand_mae:.2f} | {row.marked_mae:.2f} | "
            f"{row.demand_bias:+.2f} | {row.marked_bias:+.2f} |"
        )
    mean, error, share = paired_difference(chosen.marked_mae, chosen.demand_mae)
    lines += [
        f"| **All series** | {chosen.demand_mae.mean():.2f} | {chosen.marked_mae.mean():.2f} | "
        f"{chosen.demand_bias.mean():+.2f} | {chosen.marked_bias.mean():+.2f} |",
        "",
        f"Marked against unmarked: {mean:+.2f} ± {error:.2f} MAE (better in {share:.0%} of "
        f"{series_count} series).",
        "",
        "The method was picked on ten other simulated years (seeds 101 to 110), not on the",
        "series above. The simulator's marks are complete and exact. A shop's will not be, so",
        "expect less than this.",
        "",
        f"Models chosen across the {series_count} series: "
        + ", ".join(f"`{name}` {count}" for name, count in counts.items())
        + ".",
        "",
        "## What this shows and does not show",
        "",
        "- The newer models give a **small** improvement over the original three. Most of the",
        "  gain over a plain average comes from using the weekday at all.",
        "- Marking sold-out days makes forecasts much less low on average, but does not make",
        "  the typical daily error smaller.",
        "- Choosing a model per product is no better than always using the best single model:",
        "  its value is protection. On real data the best model may differ, and the",
        "  application measures that on each product's own sales.",
        "- The error shown in the application is the one used to choose the model, so it is",
        "  slightly optimistic. The tables above score on days the choice never saw.",
    ]
    if GRADIENT_BOOSTING in set(models.model):
        lines += [
            "- A gradient-boosted model (scikit-learn) is included for comparison only. It is",
            "  not in the application: see its row above. It adds a dependency, cannot forecast",
            "  beyond seven days and is harder to explain to a shop owner.",
        ]
    lines += [
        "",
        "## Limitations",
        "",
        "- Synthetic data is more regular than real trade and was designed by the same project",
        "  that tests against it. The drifting level in particular was written by the people",
        "  who wrote the model that follows it.",
        f"- {series_count} series from one simulator say little about how much the models differ",
        "  on a real shop. Treat gaps of a few percent as noise.",
        "- Holidays, weather, promotions and price changes are not model inputs.",
        "- Sell-outs hide demand. The correction works only on days marked sold out, and",
        "  does not remove all of the bias.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, help="write the report here instead of printing it")
    parser.add_argument(
        "--with-gradient-boosting",
        action="store_true",
        help="also evaluate a gradient-boosted model (needs scikit-learn)",
    )
    args = parser.parse_args()
    text = report(run(args.with_gradient_boosting))
    if args.out:
        args.out.write_text(text, encoding="utf-8", newline="\n")
        print(f"Wrote {args.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
