# Model evaluation

> **All figures come from SYNTHETIC data** produced by `app/ml/synthetic.py`. They show
> that the method works as intended on data with these properties. They are **not**
> evidence of accuracy for any real business.

Regenerate from `backend/`: `python -m app.ml.evaluate --out ../docs/model-evaluation.md`

## Data explored

5 simulated years of 365 days each. Averages per day:

| Product | Demand | Sold | Days sold out | Waste / (sold + waste) | Busiest | Quietest |
|---|---:|---:|---:|---:|---|---|
| Butter croissant | 27.2 | 25.0 | 32% | 17% | Sat | Mon |
| Chicken sandwich | 17.2 | 15.6 | 30% | 19% | Thu | Sun |
| Greek yoghurt | 9.4 | 9.4 | 0% | 0% | Mon | Thu |
| Sourdough loaf | 13.8 | 12.1 | 35% | 1% | Sat | Mon |

Weekday patterns are strong, so a useful forecast must take the weekday into account.
Sold-out days mean recorded sales sit below true demand.

## Method

- Rolling origin: 4 periods of 7 days, each predicted from earlier days only.
- Validation: the 28 days before the test period. Test: the last 28 days.
- MAE and RMSE are in units per day. Bias is predicted minus actual.

## Candidate models (mean over products and seeds)

| Model | Validation MAE | Test MAE | Test RMSE | Test bias |
|---|---:|---:|---:|---:|
| `weekday_average` | 3.35 | 3.31 | 4.11 | -0.32 |
| `seasonal_naive` | 4.11 | 4.08 | 5.26 | -0.00 |
| `moving_average` | 4.51 | 4.63 | 5.68 | -0.10 |

## What the application does: choose per product, then score on unseen days

Against recorded sales, which is all a real shop can measure:

| Product | Mean daily sales | Test MAE | Test RMSE | Bias |
|---|---:|---:|---:|---:|
| Butter croissant | 24.0 | 4.42 | 5.48 | -0.46 |
| Chicken sandwich | 16.0 | 3.21 | 4.06 | -0.57 |
| Greek yoghurt | 8.5 | 3.15 | 3.88 | -0.22 |
| Sourdough loaf | 12.2 | 2.51 | 3.22 | +0.21 |

The same forecasts against **true demand**, which only synthetic data reveals:

| Product | MAE | Bias | Noise floor MAE* |
|---|---:|---:|---:|
| Butter croissant | 5.32 | -1.36 | 4.86 |
| Chicken sandwich | 4.58 | -1.93 | 3.98 |
| Greek yoghurt | 3.15 | -0.22 | 2.94 |
| Sourdough loaf | 4.24 | -1.52 | 4.01 |

\* The error of the simulator's own expected demand: random noise that no forecast can
remove. A negative bias here shows that learning from sell-out days makes forecasts
too low, which in turn can overstate surplus.

Models chosen across the 20 product-and-seed cases: `weekday_average` 16, `moving_average` 2, `seasonal_naive` 2.

## Limitations

- Synthetic data is more regular than real trade and was designed by the same project
  that tests against it.
- Holidays, weather, promotions and price changes are not model inputs.
- Sell-outs hide demand (see the bias above); no correction is applied yet.
- The error shown in the application is the one used to choose the model, so it is
  slightly optimistic. The table above separates the two.
- Gradient-boosted models are not yet compared; that is Phase 2.
