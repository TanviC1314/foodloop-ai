# Charity verification

A donation listing tells a charity which business has surplus food, in which city, and (once
accepted) at which address. Anyone can register as a charity, so until an administrator has
checked one it is offered and shown nothing.

## States

| State | Meaning | Can see and accept donations |
|---|---|---|
| `pending` | Registered, not yet checked. Every new charity starts here | No |
| `verified` | An administrator has accepted it | Yes |
| `rejected` | Refused, or verification withdrawn, with a reason the charity is shown | No |

An administrator can move a charity between any two states, so a mistake can be undone.
Rejecting needs a reason. Verifying needs a registration number on file.

## What "not verified" blocks

- `GET /donations/available` and accepting a donation return **403**.
- It is never told of a new listing, and does not appear among a shop's matched charities.
  Nor is it counted among those left out for not fitting: it is not a candidate at all.

## What it does not block

- A donation the charity **already accepted** stays with it. It can schedule, confirm
  collection or withdraw. Taking food away from a charity that is on its way would hurt the
  shop more than it protects it. The admin screen shows how many such donations it holds.
- Signing in, editing its profile, and reading its notifications.

A decision applies to requests that start after it is saved. One already in flight at that
instant can still complete.

## What a charity must give

A **registration number**, as on the official register, 3 to 40 characters. Charities that
registered before this existed have none: they are `pending`, and cannot be verified until
they add one on the Profile screen.

## Changing details later

Changing the **name** or the **registration number** puts a verified or rejected charity
back to `pending`, so a verified charity cannot rename itself to impersonate another.
Case and spacing do not count as a change. Other details (address, categories, hours,
location) do not need a new check. A rejected charity corrects its details to ask again.

## What an administrator sees

For each charity: name, registration number, address, contact name and email, when it
registered, its state and any reason, how many accepted donations it holds, and how many
**other** accounts gave the same registration number. A repeat is a warning sign: only one
of them can be the real organisation.

The software does **not** check a number against any register, or that the contact
represents the organisation. The administrator does that, outside the software.

## Records

- Every verification, rejection and resubmission is stored in `audit_logs` with who did it
  and a plain-words description, and shown under **Activity**. Entries are never changed.
- The charity gets an in-app [notification](notifications.md) of each decision, with the
  reason if it was rejected.
- Decisions lock the charity's row, so two administrators cannot decide at once: the second
  is told it was already decided.

## Creating administrators

Administrators cannot register through the web or the API. An operator creates one on the
server:

```powershell
docker compose exec backend python -m app.cli create-admin admin@example.com "Your Name"
```

The password is asked for twice and not shown. It must meet the same rules as any other
(8 to 72 bytes). When input is piped, one line is read instead, so it never appears on a
command line.

## Not covered yet

- Administrators cannot manage users or businesses, deactivate accounts, or review reported
  listings. The brief asks for these.
- Verification is one-off. There is no expiry or periodic re-check, so a charity struck off
  the register stays verified until someone notices.
- No document upload and no automatic lookup.
- Administrators get no notice of new charities waiting; they open the screen to see.
- An administrator cannot be deactivated or have a password reset from the application.
