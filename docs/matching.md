# Charity matching

Rule-based on purpose: every result can be explained, and nothing is learned from data we
do not have. The code is [`backend/app/services/matching.py`](../backend/app/services/matching.py).

## Hard requirements

A charity that fails any of these is not a match. Each failure is reported.

| Requirement | Rule |
|---|---|
| City | Same city as the shop, ignoring case and spacing |
| Food category | The charity accepts the product's category |
| Storage | Chilled food needs refrigeration; frozen food needs a freezer |
| Collection hours | At least 15 minutes of the remaining pickup window fall inside the charity's daily hours |

Collection hours are local times in the installation's timezone. Only the next 14 days of
a longer pickup window are considered.

## Score

Eligible charities are ranked out of 100.

| Part | Points | Meaning |
|---|---:|---|
| Collection hours | 60 | Share of the pickup window the charity could collect in |
| How soon | 25 | Less waiting before the first possible collection scores more |
| Capacity | 15 | Collections a day the charity can make, full marks at 10 |

Ties are listed alphabetically. The weights are judgement calls, not measurements: they
favour getting food collected before it spoils, and should be revisited after a pilot.

## Where it is used

- A shop sees the ranked charities for each open listing, with reasons, the score parts and
  counts of why others did not match.
- A charity sees only the open listings it is eligible for, and how many were left out.

Matches are computed when requested, so profile changes take effect immediately.

## Not covered yet

- **Distance.** Neighbouring towns do not match, and a large city is treated as one place.
  Coordinates can be stored through the API but are not used until Phase 2.
- **Quantity.** Charities do not state how much they can carry.
- **Daily capacity** affects the score only. The limit is enforced once donations can be
  accepted, since there is nothing to count before then.
- **Dietary requirements** beyond the food categories a charity accepts.
- Charities are not verified.
