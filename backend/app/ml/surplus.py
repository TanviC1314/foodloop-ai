"""Turn a demand forecast into per-batch surplus and a recommended action.

Assumptions: stock figures are as of the start of today, customers get the oldest stock
first, and food can be sold up to and including its expiry date.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

# Collection needs arranging, so surplus this close to expiry should be offered now.
DONATE_WITHIN_DAYS = 2
REDUCE_ORDER_SHARE = 0.2


class Action(StrEnum):
    NONE = "none"
    MARKDOWN = "markdown"
    DONATE = "donate"
    REMOVE = "remove"
    REVIEW = "review"


@dataclass(frozen=True)
class Batch:
    id: int
    quantity: float
    expiry_date: date


@dataclass(frozen=True)
class Outlook:
    batch: Batch
    # Quantity expected to be unsold at expiry. None when that cannot be known: the batch
    # expires after the forecast period, has already expired, or there is no forecast.
    surplus: float | None
    action: Action
    reason: str


def project_leftovers(
    batches: Sequence[Batch], demand: Mapping[date, float], today: date
) -> dict[int, float]:
    """Unsold quantity at expiry for each batch that expires within the forecast days.

    `demand` maps each consecutive day, starting today, to expected sales.
    """
    queue = sorted(
        (b for b in batches if b.expiry_date >= today), key=lambda b: (b.expiry_date, b.id)
    )
    remaining = {batch.id: batch.quantity for batch in queue}
    for day in sorted(demand):
        wanted = max(demand[day], 0.0)
        for batch in queue:
            if batch.expiry_date < day:
                continue
            sold = min(remaining[batch.id], wanted)
            remaining[batch.id] -= sold
            wanted -= sold
    last_day = max(demand, default=None)
    return {b.id: remaining[b.id] for b in queue if last_day and b.expiry_date <= last_day}


def round_down(quantity: float, whole_units: bool) -> float:
    """Never promise more food than expected: round surplus down to a usable amount."""
    step = 1 if whole_units else 10
    # The small allowance stops 5.9999999 from becoming 5.
    return math.floor(quantity * step + 1e-6) / step


def assess_batches(
    batches: Sequence[Batch],
    demand: Mapping[date, float] | None,
    today: date,
    *,
    donatable: bool,
    whole_units: bool,
) -> list[Outlook]:
    """`demand` is None when there is no forecast for the product."""
    leftovers = project_leftovers(batches, demand, today) if demand else {}
    outlooks = []
    for batch in sorted(batches, key=lambda b: (b.expiry_date, b.id)):
        days = (batch.expiry_date - today).days
        surplus = None
        if days < 0:
            action = Action.REMOVE
            reason = "Past its expiry date. Do not sell or donate it."
        elif demand is None:
            urgent = days <= DONATE_WITHIN_DAYS
            action = Action.REVIEW if urgent else Action.NONE
            reason = "Not enough sales history to forecast."
            if urgent:
                reason += f" It expires {_when(days)}, so check it yourself."
        elif batch.id not in leftovers:
            action = Action.NONE
            reason = "Expires after the forecast period."
        else:
            surplus = round_down(leftovers[batch.id], whole_units)
            action, reason = _recommend(batch, surplus, days, donatable)
        outlooks.append(Outlook(batch, surplus, action, reason))
    return outlooks


def should_order_less(outlooks: Sequence[Outlook]) -> bool:
    """True when a large share of the stock expiring in the period is predicted unsold."""
    assessed = [o for o in outlooks if o.surplus is not None]
    stock = sum(o.batch.quantity for o in assessed)
    return stock > 0 and sum(o.surplus for o in assessed) / stock >= REDUCE_ORDER_SHARE


def _recommend(batch: Batch, surplus: float, days: int, donatable: bool) -> tuple[Action, str]:
    if surplus <= 0:
        return Action.NONE, "Expected to sell before it expires."
    # Worded to read correctly for one item or many.
    finding = (
        f"Likely unsold: about {_amount(surplus)} of {_amount(batch.quantity)}. "
        f"Expires {_when(days)}."
    )
    if not donatable:
        return Action.MARKDOWN, f"{finding} Not a donatable product, so discount it."
    if days <= DONATE_WITHIN_DAYS:
        return Action.DONATE, f"{finding} Offer for donation now to allow time for collection."
    return (
        Action.MARKDOWN,
        f"{finding} There is still time to discount; donate any remainder "
        f"{DONATE_WITHIN_DAYS} days before expiry.",
    )


def _amount(quantity: float) -> str:
    """Plain digits: 20.0 becomes "20", and large numbers never turn into 1e+06."""
    return f"{quantity:.3f}".rstrip("0").rstrip(".")


def _when(days: int) -> str:
    return {0: "today", 1: "tomorrow"}.get(days, f"in {days} days")
