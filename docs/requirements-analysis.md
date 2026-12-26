# Requirements analysis

## The problem

Small food businesses usually discover surplus at closing time, when it is too late to
discount or donate it. FoodLoop AI has to answer one question early enough to act on it:

> Which stock is unlikely to sell before it expires, how much of it, and who can take it?

An inventory system records what is on the shelf. FoodLoop adds a forecast of what will
leave the shelf, compares the two per batch and expiry date, and turns the difference into
a donation with a tracked lifecycle.

## Core flow

1. A shop records products, stock batches (each with an expiry date) and sales.
2. A forecast estimates daily demand per product.
3. Demand is consumed against batches, earliest expiry first. What is left at expiry is
   the predicted surplus.
4. The shop turns a surplus batch into a donation listing.
5. Eligible charities are ranked; one accepts, collects and completes the donation.

Every step depends on the one before it, so Phase 1 is built in that order.

## Decisions taken to resolve open points

| Topic | Decision | Reason |
|---|---|---|
| Stock granularity | Stock is held in **batches**; a product has many | Expiry belongs to a delivery or bake, not to a product |
| Stock changes | Quantity changes only through **movements** | Gives a complete history; no silent edits |
| Deleting | Products and batches are archived, not erased | History must survive for forecasting and audit |
| Businesses per owner | One | Keeps ownership checks simple; can be relaxed later |
| Admin accounts | Never self-registered | Created by an operator |
| Charity access | Nothing is shown until an administrator verifies it | A listing reveals who has surplus food and where |
| Existing charities | Become pending when verification arrives | They were never checked |
| Donations a charity already holds | Stay with it if verification is withdrawn | Do not strand a collector who is on the way |
| Changing name or registration number | Needs checking again | Otherwise a verified charity could take another's name |
| Reported listings | Stay up until an administrator decides | One mistaken report should not take food off offer |
| Suspended accounts | Their unfinished listings are cancelled, their claims freed | Food must not wait on someone who cannot act |
| Sales history | One row per product per day | Matches the forecasting grain and makes duplicates unambiguous |
| Imported sales and stock | An import never changes stock | Past sales left the shelf before the current count |
| Conflicting rows in one file | All of them are rejected | Guessing a total would corrupt demand history |
| Re-imported days | The saved value is kept | An upload must not silently rewrite history |
| Days without a sales record | Unknown, not zero | A till export may simply not cover them |
| Forecast without enough history | No figure at all | An invented number is worse than none |
| When to suggest donating | Surplus expiring within 2 days | Collection needs arranging |
| Donation listing | One batch per listing | Simple matching in Phase 1 |
| Listed stock | Reserved when listed, released on cancel or expiry | Prevents selling or listing the same food twice |
| Food safety on listing | The business must confirm it | Software cannot judge whether food is safe |
| Latest pickup time | End of the expiry date | Food must not be collected after it expires |
| Editing listed food | Storage, category, donatable flag and expiry are locked | A charity may rely on them |
| Shop address | Not shown to charities before acceptance | Share only what is needed to decide |
| Location | Straight-line distance if both sides saved one, otherwise same city | Existing accounts keep working |
| Source of coordinates | Typed, or read from the device; no geocoding service | No address leaves the installation |
| Travel limit | Set by each charity, 10 km unless changed | Only the charity knows how far it can go |
| What charities see | Only listings they can take | Prevents food going where it cannot be stored |
| Accepted but not collected | Flagged overdue, never auto-expired | Software cannot know if the food left |
| Who completes a donation | The business | A second party closes the record |
| Daily capacity | Counted per scheduled collection | That is when the day is known |
| Acceptance rate | Accepted ÷ (accepted + expired unclaimed) | Open or withdrawn listings are not outcomes |
| Dashboard totals | Per unit, never summed across units | 3 kg plus 6 loaves is meaningless |
| Repeated stock rows | Same product and dates is skipped | A re-upload must not double stock |
| Who is told of a new donation | Only charities that match it | A message nobody can act on is noise |
| Collection reminder | Both sides, 2 hours ahead, written on demand | No scheduler is needed while messages are in-app only |
| Charity withdrawal | The shop is told, though the brief does not list it | Otherwise it waits for a collector who is not coming |
| Products from a stock file | Created only with category, unit, price and storage given | Storage and category affect food safety |
| Forecast vs. charity matching | Transparent, rule-based matching in Phase 1 | Every score can be explained |
| Authentication | Email and password with JWT, roles enforced from Phase 1 | Ownership cannot be retrofitted safely; hardening is Phase 3 |

## Food safety boundaries

- An expired batch can never be listed for donation.
- Chilled and frozen products can only be matched to partners with that storage.
- A product can be marked as not donatable.
- The software supports a decision. The business remains responsible for judging whether
  food is safe to give away; "use by" and "best before" rules differ by country.

## Risks

| Risk | Mitigation |
|---|---|
| No real sales data | Clearly labelled synthetic generator; no real-world claims |
| Very short history per product | Baseline model first; report when data is too thin to evaluate |
| Stock-outs hide true demand | Documented limitation; sales are a lower bound on demand |
| Concurrent stock changes or acceptances | Row locks and database constraints |
