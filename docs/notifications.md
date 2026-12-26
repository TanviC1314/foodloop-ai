# Notifications

Notifications appear inside the application only. Nothing is emailed, texted or pushed to a
phone, so a person learns of them when they have the application open. The unread count is
checked every 30 seconds while the page is visible, and on every change of screen.

## Who is told what

| Event | Who is told |
|---|---|
| A donation is listed | Every active charity that [matches](matching.md) it |
| A charity accepts | The shop |
| A collection time is booked or changed | The shop |
| A collection is two hours away or less | The charity and the shop |
| A charity withdraws | The shop; and, if still open, the other matching charities |
| The shop cancels a donation that a charity holds | That charity |
| An administrator verifies or rejects a charity | That charity, with the reason if rejected ([how](verification.md)) |
| An administrator removes a listing, or suspends its shop | The shop; and a charity holding it |
| A charity holding a donation is suspended | The shop; and, if still open, the other matching charities |
| A report is upheld or dismissed | The charity that reported, with the note ([how](administration.md)) |

Cancelling a donation nobody has accepted sends nothing. The earlier "new donation" message
is then shown as no longer available.

Collection confirmed, completion and expiry send nothing.

## Reminders

- One reminder per booked time. Moving the collection to a later time earns a new one.
- No reminder when the time was booked two hours or less ahead: both sides have just been
  told.
- There is no background scheduler. A reminder is written the first time anyone asks for
  notifications after it falls due. While reminders are visible only inside the application
  this has the same effect, but its timestamp is when it was written, and email reminders
  would need a real scheduled job.
- Row locks stop simultaneous requests from sending a reminder twice.

## Record keeping

A notification is saved in the same transaction as the change it reports. Its wording is
fixed at that moment, so later edits to a name or a time do not rewrite it. Times in the
text use the installation's timezone (`APP_TIMEZONE`). Each user can read and mark only
their own.

## Limits

- A charity that registers or changes its profile after a donation was listed gets no
  message about it. The listing still appears under Available if it matches.
- No preferences: a user cannot turn a kind of notification off.
- Old notifications are never deleted, and the screen shows the latest 50.
