# Donation analytics

What became of donation listings. A shop sees its own under **Analytics**; an administrator
sees the whole platform under **Donations**. Both are computed from stored records when the
page loads.

## Which listings are counted

Every figure on the page describes the listings **created** in the chosen period (30 days,
90 days, 12 months or all time), whatever happened to them later. A period of 30 days is
today and the 29 days before it, starting at midnight in the installation's timezone.

This differs from the [dashboard](dashboard.md), which counts collections by the week they
happened and everything else over all time, so the two will not always agree.

## Outcomes

Each listing is in exactly one:

| Outcome | Meaning |
|---|---|
| Collected | Picked up, whether or not the shop has marked it complete |
| Nobody accepted | Expired without any charity accepting |
| Claim withdrawn | Expired after every charity that accepted had given it up |
| Cancelled | Taken back by the shop, with or without a claim |
| Still open | Waiting for a charity |
| Awaiting pickup | Accepted or scheduled, including overdue ones |

## Figures

| Figure | Definition |
|---|---|
| Ended in collection | Collected ÷ (collected + nobody accepted + claim withdrawn). Cancelled and unfinished listings have not shown whether a charity would take them |
| Typical wait for a charity | Median time from listing to the **first** acceptance, over listings accepted at least once |
| Typical time to collect | Median time from the acceptance that **succeeded** to confirmed collection |
| Food collected | Quantity collected, per unit. Units are never added together |
| Value | Quantity collected × the product's selling price **today**. Not money earned or saved, and not shown across shops |
| Claims withdrawn | Every withdrawal, including on listings another charity later collected |
| How long charities had | Listing to end of pickup window: under 4 hours, 4 to 24 hours (inclusive), over 24 hours |

The **dashboard's** acceptance rate counts listings that were *accepted*; this page's rate
counts those that were *collected*.

## Reading it with care

- Percentages appear only once at least 5 listings have finished. Below that, counts are
  shown ("1 of 3"), because one listing would swing a percentage by a third or more.
- Differences between rows are not tested for chance. If listings with longer windows are
  collected more often, other things may differ too: the food, the day or the time of day.
- A median over a handful of listings can be moved a long way by the next one.
- The times are when someone pressed a button. A collection confirmed late looks slow.
- Cities are grouped by their typed name; two places with the same name are merged, and a
  misspelling is its own city.

## Limits

- Charities have no analytics of their own.
- No export, no custom date range, and no comparison between two periods.
- No chart over time; the dashboard has collections per week.
- All listings in the period are loaded and counted by the application. That is fine at pilot
  scale and would need database aggregation for a large platform.
