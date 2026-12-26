# Architecture

A modular monolith: one API, one database, one web client. The ML code is a separate
package inside the backend with no dependency on HTTP.

```mermaid
flowchart LR
    UI["React + TypeScript<br/>(Vite, Tailwind)"] -->|REST / JSON| API
    subgraph Backend["FastAPI application"]
        API["api/<br/>routing, auth, status codes"] --> SVC["services/<br/>business rules, transactions"]
        SVC --> MODELS["models/<br/>SQLAlchemy"]
        SVC --> ML["ml/<br/>pure Python: DataFrames in,<br/>forecasts out"]
    end
    MODELS --> DB[("PostgreSQL")]
```

## Layer rules

- `api/` parses requests, checks who is calling and returns schemas. No business rules.
- `services/` holds the rules and owns transactions. Services raise domain errors
  (`app/core/errors.py`), never HTTP errors.
- `models/` describes tables and constraints. The database is the last line of defence.
- `ml/` never imports `api`, `services` or `models`. It can be run and tested from a
  notebook with a CSV file.
- `schemas/` are the public contract; ORM objects are never returned unfiltered.

## Request flow example: recording waste

1. `POST /api/v1/inventory/{batch_id}/movements`
2. The token is decoded and the caller's business is loaded.
3. The service locks the batch row, checks it belongs to that business and that stock
   will not go negative.
4. The quantity update and the movement record are committed together.

## Security (current state)

- Passwords hashed with bcrypt; short-lived JWT access tokens.
- Every inventory query is scoped to the caller's business. Another business's record
  returns 404, not 403, so ids cannot be probed.
- Secrets come from environment variables; the API refuses to start without them.
- Roles are checked on every route. Administrators can only be created by an operator on
  the server, and a charity sees no donations until an administrator verifies it
  ([details](verification.md)).
- An administrator can suspend an account, which takes effect on its next request
  ([details](administration.md)).
- Not yet done (Phase 3): refresh tokens, rate limiting, password reset, and moving the
  web client's token out of `localStorage`.

## Background work

There is no scheduler yet. Unclaimed, lapsed listings are closed, and their stock returned,
at the start of the next request that reads or changes inventory, forecasts or donations.
Collection reminders are written the same way, when notifications are next asked for
([details](notifications.md)). Email reminders would need a real scheduled job.
