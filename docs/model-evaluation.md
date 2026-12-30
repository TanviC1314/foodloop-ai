# Model evaluation

> **All figures come from SYNTHETIC data** produced by `app/ml/synthetic.py`. They show
> how the methods compare on data with these properties. They are **not** evidence of
> accuracy for any real business.

Regenerate from `backend/`: `python -m app.ml.evaluate --with-gradient-boosting --out ../docs/model-evaluation.md` (the flag needs scikit-learn from `requirements-dev.txt`).

## Data explored

10 simulated years of 365 days each, four products: 40 series. Averages per day:

| Product | Demand | Sold | Days sold out | Waste / (sold + waste) | Busiest | Quietest |
|---|---:|---:|---:|---:|---|---|
| Butter croissant | 27.1 | 25.0 | 31% | 17% | Sat | Mon |
| Chicken sandwich | 17.1 | 15.6 | 31% | 19% | Thu | Sun |
| Greek yoghurt | 9.3 | 9.3 | 0% | 0% | Sat | Thu |
| Sourdough loaf | 13.3 | 11.9 | 32% | 1% | Sat | Mon |

Weekday patterns are strong, so a useful forecast must take the weekday into account.
Sold-out days mean recorded sales sit below true demand. The simulator also lets the
average level drift over the year, which rewards models that follow recent sales.

## Method

- Each series is split. The **last 84 days** (twelve weeks) are the test
  period. Everything earlier is validation.
- Rolling origin: a model predicts each 7-day period using only the
  days before it.
- **Choosing**, as in the application: backtest every model on the last 4
  periods (28 days) of the validation days; the lowest MAE wins.
- **Scoring**: the chosen model is run over the 12 test periods.
- MAE and RMSE are in units per day. Bias is predicted minus actual.
- *Versus weekday average* is the paired difference in test MAE over the same series,
  with its standard error. A difference of less than about two standard errors is
  indistinguishable from chance.

## Each model on its own (mean over all series)

| Model | Validation MAE | Test MAE | Test RMSE | Test bias | Versus weekday average | Better in |
|---|---:|---:|---:|---:|---:|---:|
| `level_profile` | 3.39 | 3.18 | 3.96 | -0.33 | -0.08 ± 0.02 | 75% |
| `blend` | 3.42 | 3.20 | 3.98 | -0.38 | -0.06 ± 0.01 | 80% |
| `gradient_boosting` | 3.53 | 3.23 | 4.02 | -0.36 | -0.03 ± 0.03 | 60% |
| `decaying_weekday_average` | 3.47 | 3.24 | 4.06 | -0.36 | -0.02 ± 0.02 | 57% |
| `weekday_average` | 3.50 | 3.26 | 4.06 | -0.44 | reference | - |
| `seasonal_naive` | 4.21 | 4.00 | 5.24 | -0.10 | +0.74 ± 0.07 | 5% |
| `moving_average` | 4.53 | 4.53 | 5.58 | -0.33 | +1.27 ± 0.15 | 15% |

## What the application does: choose per product, then score on unseen days

| Way of choosing | Test MAE |
|---|---:|
| Before: best of the original three (`weekday_average`, `moving_average`, `seasonal_naive`) | 3.31 |
| Now: best of all 6 | 3.19 |

Now against before: -0.12 ± 0.04 MAE (better in 60% of 40 series).

Against recorded sales, which is all a real shop can measure:

| Product | Mean daily sales | Test MAE | Test RMSE | Bias |
|---|---:|---:|---:|---:|
| Butter croissant | 24.4 | 4.30 | 5.41 | -0.41 |
| Chicken sandwich | 15.2 | 3.16 | 3.92 | -0.59 |
| Greek yoghurt | 7.8 | 2.71 | 3.43 | -0.27 |
| Sourdough loaf | 11.8 | 2.60 | 3.20 | -0.14 |

The same forecasts against **true demand**, which only synthetic data reveals:

| Product | MAE | Bias | Noise floor MAE* |
|---|---:|---:|---:|
| Butter croissant | 5.78 | -1.90 | 5.30 |
| Chicken sandwich | 4.33 | -1.76 | 3.86 |
| Greek yoghurt | 2.71 | -0.27 | 2.55 |
| Sourdough loaf | 3.74 | -1.27 | 3.45 |

\* The error of the simulator's own expected demand: random noise that no forecast can
remove. The forecasts are already close to it. The remaining gap is mostly the negative
bias: learning from sell-out days makes forecasts too low, which in turn can overstate
surplus. Marking the sold-out days corrects part of this.

## Marking sold-out days

The application lets a shop mark the days a product ran out. Demand on those days is
then estimated, as the demand to expect given it was at least what sold, before any
model sees them. Both columns are against **true demand** on the test days; the second
also chooses the model with the marks.

| Product | MAE unmarked | MAE marked | Bias unmarked | Bias marked |
|---|---:|---:|---:|---:|
| Butter croissant | 5.78 | 5.99 | -1.90 | -0.84 |
| Chicken sandwich | 4.33 | 4.31 | -1.76 | -1.14 |
| Greek yoghurt | 2.71 | 2.71 | -0.27 | -0.27 |
| Sourdough loaf | 3.74 | 3.71 | -1.27 | -0.56 |
| **All series** | 4.14 | 4.18 | -1.30 | -0.71 |

Marked against unmarked: +0.04 ± 0.04 MAE (better in 25% of 40 series).

The method was picked on ten other simulated years (seeds 101 to 110), not on the
series above. The simulator's marks are complete and exact. A shop's will not be, so
expect less than this.

Models chosen across the 40 series: `level_profile` 21, `decaying_weekday_average` 6, `weekday_average` 5, `blend` 4, `moving_average` 3, `seasonal_naive` 1.

## What this shows and does not show

- The newer models give a **small** improvement over the original three. Most of the
  gain over a plain average comes from using the weekday at all.
- Marking sold-out days makes forecasts much less low on average, but does not make
  the typical daily error smaller.
- Choosing a model per product is no better than always using the best single model:
  its value is protection. On real data the best model may differ, and the
  application measures that on each product's own sales.
- The error shown in the application is the one used to choose the model, so it is
  slightly optimistic. The tables above score on days the choice never saw.
- A gradient-boosted model (scikit-learn) is included for comparison only. It is
  not in the application: see its row above. It adds a dependency, cannot forecast
  beyond seven days and is harder to explain to a shop owner.

## Limitations

- Synthetic data is more regular than real trade and was designed by the same project
  that tests against it. The drifting level in particular was written by the people
  who wrote the model that follows it.
- 40 series from one simulator say little about how much the models differ
  on a real shop. Treat gaps of a few percent as noise.
- Holidays, weather, promotions and price changes are not model inputs.
- Sell-outs hide demand. The correction works only on days marked sold out, and
  does not remove all of the bias.
