# Charity matching

Rule-based on purpose: every result can be explained, and nothing is learned from data we
do not have. The code is [`backend/app/services/matching.py`](../backend/app/services/matching.py).

## Hard requirements

Only **verified** charities are considered at all ([why](verification.md)). A charity that
fails any of these is not a match. Each failure is reported.

| Requirement | Rule |
|---|---|
| Nearness | See below: distance where both have saved a location, otherwise the same city |
| Food category | The charity accepts the product's category |
| Storage | Chilled food needs refrigeration; frozen food needs a freezer |
| Collection hours | At least 15 minutes of the remaining pickup window fall inside the charity's daily hours |

Collection hours are local times in the installation's timezone. Only the next 14 days of
a longer pickup window are considered.

There is one more requirement:

| Requirement | Rule |
|---|---|
| Daily limit | On at least one day it could collect, the charity has booked fewer collections than it can make |

Donations accepted but not yet given a time do not count towards a day's limit.

## Distance

Shops and charities may save a location (latitude and longitude). Each charity sets the
furthest it will travel, from 1 to 200 km, 10 km unless changed.

- **Both locations saved:** the straight-line (great-circle) distance must be within the
  charity's limit. City names are ignored, so a neighbouring town can match, and the far
  side of a large city can be ruled out.
- **Either one missing:** they must be in the same city, ignoring case and spacing.

A straight line is shorter than any road journey, sometimes much shorter across a river or
estuary. Set the limit with that in mind.

### Where locations come from

A person types them, copies them from a map, or presses **Use my current location**. No
address is sent to a geocoding service, so nothing leaves the installation. The cost is
that nobody checks a location against its address, and a desktop browser can be wrong by
kilometres. The screen says how accurate a device reading claims to be.

Browsers only report a location over HTTPS or on `localhost`.

### What others see

Coordinates are never returned to the other side. They see the distance, to the nearest
0.1 km. A charity that kept changing its own location could use those distances to estimate
where a shop is. Verification narrows this to charities an administrator has checked, but
does not remove it.

## Score

Eligible charities are ranked out of 100.

| Part | Points | Meaning |
|---|---:|---|
| Collection hours | 35 | Share of the pickup window the charity could collect in |
| Distance | 25 | Full marks next door, falling evenly to none at 20 km. 12 if unknown |
| How soon | 15 | Less waiting before the first possible collection scores more |
| Free capacity | 10 | Collections still free on that day, full marks at 10 |
| Follow-through | 10 | Of claims in the last 90 days, the share collected rather than given up |
| Sharing round | 5 | Fewer donations taken on in the last 30 days, from any shop; none at 10 or more |

**Follow-through** assumes one collection and one withdrawal before counting, so a new
charity starts at 5 and a single mishap does not ruin its standing. Claims ended by someone
else (a cancelled listing, a suspension) are not counted. The shop sees the points, not the
numbers behind them.

The score only orders the shop's list and is recorded on a claim. It does not decide who is
told of a listing or who can accept it first.

The distance scale is the same for everyone, whatever their travel limit. An unknown
distance earns a middle value, so a charity without a location can rank above one that is
known to be far off.

Ties are listed alphabetically. The weights are judgement calls, not measurements: they
favour getting food collected before it spoils, and should be revisited after a pilot.

## Where it is used

- A shop sees the ranked charities for each open listing, with distances, reasons, the
  score parts and counts of why others did not match.
- A charity sees only the open listings it is eligible for, and how many were left out.
- The same rules decide who is [told](notifications.md) of a new listing and who can
  accept it.

Matches are computed when requested, so profile changes take effect immediately. A
donation already accepted is not affected: nearness is settled on accepting.

## Not covered yet

- **Travel time and roads.** Only straight-line distance.
- **Quantity.** Charities do not state how much they can carry.
- **Learning from outcomes.** The history parts are fixed rules, and have not been tested
  against real behaviour. The daily limit is also enforced when a collection is
  [scheduled](workflow.md).
- **Dietary requirements** beyond the food categories a charity accepts.
