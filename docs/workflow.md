# Donation workflow

```mermaid
stateDiagram-v2
    [*] --> available : shop lists food
    available --> accepted : charity accepts
    accepted --> collection_scheduled : charity picks a time
    collection_scheduled --> collection_scheduled : charity changes it
    collection_scheduled --> collected : charity or shop confirms
    collected --> completed : shop completes
    accepted --> available : charity gives up
    collection_scheduled --> available : charity gives up
    available --> cancelled : shop cancels
    accepted --> cancelled : shop cancels, with a reason
    collection_scheduled --> cancelled : shop cancels, with a reason
    available --> expired : pickup window ends
    completed --> [*]
    cancelled --> [*]
    expired --> [*]
```

If a charity gives up after the pickup window has ended, the listing goes to `expired`
instead of back to `available`.

## Rules

| Step | Conditions |
|---|---|
| Accept | The listing is available, its window is open, and the charity [matches](matching.md) |
| Schedule | Inside the pickup window and the charity's hours, not in the past, within its daily limit; category and storage are checked again |
| Confirm collection | A time is scheduled and the pickup window has started |
| Cancel | Not yet collected; a reason is required once a charity holds it |

## Stock

Listing removes the quantity from its batch. `cancelled` and `expired` put it back.
`available`, `accepted` and `collection_scheduled` keep it set aside. From `collected` on,
the food has left the shop and nothing returns.

## Why accepted donations do not expire

Once a charity holds a listing, the software cannot know whether the food has physically
left. Returning it to stock automatically could invent food that is gone. It is flagged
**overdue** instead, and a person either confirms the collection or cancels.

## Safety of concurrent actions

Every change locks the listing row first. Scheduling also locks the charity, so two
bookings cannot both take the last place of the day. A partial unique index allows only one
active claim per listing.

## Record keeping

Every status change is stored with its time and the user who made it; automatic expiry has
no user. Claims that were given up or cancelled are kept.

## Suggested collection times

For a donation a charity holds, `GET /claims/{id}/suggested-times` offers up to three times,
each with its reason. Choosing one only fills in the form.

In order of preference:

1. the time of a collection already booked **at the same shop**, so one trip covers both;
2. the soonest time that leaves **30 minutes** to get there (said plainly if it is within
   30 minutes of the last moment);
3. a later time the same day, if three hours or more remain, and the first time on later days.

Every suggestion is inside the pickup window and the charity's collection hours, is rounded
to a quarter hour, and is on a day below the charity's daily limit. If none can be made, the
reason is given.

These are fixed rules, not a prediction. They know nothing of traffic, travel time or who is
available, and do not group collections from different shops that happen to be near each
other.
