# Dashboard figures

Every figure is computed from stored records when the page loads. Nothing is cached or
estimated beyond the forecast itself.

| Figure | Definition |
|---|---|
| Batches at risk | Batches on the shelf that are expired or expire within 3 days. Food already set aside for donation is not counted |
| Predicted surplus | From the latest [forecast run](model-evaluation.md), totalled per unit |
| Surplus value | Predicted surplus × the product's current selling price |
| Active donations | Listings waiting for a charity, accepted or scheduled |
| Completed donations | Listings the shop has marked complete |
| Food rescued | Quantity of listings that are collected or completed, all time |
| Acceptance rate | Listings accepted at least once ÷ (those + listings that expired with nobody accepting) |
| Donations per week | Collections confirmed in each of the last 8 weeks, Monday to Sunday, in the shop's timezone |

## Choices worth knowing

- **Units are never added together.** 6 units and 2.5 kg are shown side by side.
- **Unknown is not zero.** Without a forecast the surplus shows a dash, and products with
  too little history are counted separately.
- **A forecast goes stale.** It is marked out of date if it is from an earlier day or the
  stock on the shelf has changed since.
- **Listings still open, or cancelled by the shop before anyone accepted, do not affect the
  acceptance rate**: neither says anything about whether charities want the food.
- There is no weight conversion, so food rescued cannot be reported in kilograms for
  products sold by the unit.
