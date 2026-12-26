# Administration

What an administrator can see and do. Creating an administrator, and deciding whether a
charity is genuine, are described under [charity verification](verification.md).

## Screens

| Screen | Shows | Can do |
|---|---|---|
| **Charities** | Organisations and their verification state | Verify, reject, withdraw verification |
| **Reports** | Problems charities have reported about listings | Uphold or dismiss |
| **Users** | Every account, with its role and business or charity | Suspend, restore |
| **Businesses** | Each shop, its owner and listing counts | Open its records or owner account |
| **Records** | Every listing from every shop, with its full status history | Remove an unfinished listing |
| **Analytics** | [Donation figures](analytics.md) across the platform | |
| **Activity** | Every administrator decision | |

Administrators see business addresses, owners' names and email addresses. They cannot see a
shop's stock or sales, and cannot edit anyone's details or listings.

## Suspending an account

Suspension needs a reason and takes effect at once: the account cannot sign in, and a
session already open is refused on its next request. What it had in progress is dealt with
in the same transaction.

| Account | What happens |
|---|---|
| Shop owner | Every unfinished listing (available, accepted or booked) is cancelled, the food goes back to stock, and a charity holding one is told not to collect |
| Charity | Donations it holds are freed. If the pickup window is still open they are offered to others; if not, they expire and the food goes back to stock. The shop is told |
| Administrator | It loses access |

Collected and completed listings are history and are not changed.

**Restoring** an account lets it sign in again. It does not bring back listings or claims the
suspension ended.

An administrator cannot suspend their own account, so there is always one who can act.
Another administrator can be suspended.

The reason is kept in the activity record. It is not sent to the suspended account, which
only sees that signing in is refused.

## Reported listings

A verified charity can report a listing it is being offered, and any charity can report one
it has accepted before, even after it was collected. It gives a category (food safety, not
as described, not there to collect, other) and says what happened. It can report a listing
once.

**A report changes nothing by itself.** The listing stays up and can still be accepted until
an administrator decides, so one mistaken or malicious report cannot take food off offer.
The other side of that: an unsafe listing stays visible until someone looks. Nobody is
alerted, so the administrator has to check the **Reports** count.

Deciding needs a note, which the reporting charity is sent.

| Decision | Effect |
|---|---|
| **Uphold**, listing unfinished | The listing is removed; the shop and any holder are told, with the note |
| **Uphold**, listing collected or closed | Recorded only; the shop is not told |
| **Dismiss** | Nothing happens to the listing |

Upholding one report upholds every open report about the same listing. Removing a listing
from **Records** does the same.

The shop is never told which charity reported it, or which administrator acted: in its
listing history the action is by "FoodLoop administrator". The note is passed on as written,
so it should not name the reporter.

## Records

Suspensions, restorations, removals and report decisions are written to `audit_logs` in the
same transaction as the change, with who did it and a plain-words description. Entries are
never edited.

Row locks make simultaneous actions safe: a listing or claim made while its account is being
suspended does not survive, two administrators cannot suspend each other at the same moment,
and a report is decided once.

## Not covered yet

- No alert to administrators when a report or a new charity arrives.
- Administrators cannot edit a user's or a business's details, delete an account, or reset
  a password.
- Every administrator has the same powers; there are no narrower admin roles.
- No pattern is drawn from reports, such as a shop reported repeatedly. The open count is
  shown per business; history is under **Reports**.
- A shop cannot reply to a report or appeal a decision inside the application.
