# FoodLoop AI

[![CI](https://github.com/TanviC1314/foodloop-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/TanviC1314/foodloop-ai/actions/workflows/ci.yml)

Food surplus prediction and redistribution for small shops, cafés, bakeries and grocers.

> **Status: Phase 1 (core MVP) features are complete.** The flow works end to end: stock
> and sales import, surplus prediction, listing, matching, acceptance, collection and a
> dashboard. It is not ready for real users: see [Limitations](#limitations) and the
> [roadmap](docs/roadmap.md).

## The problem

Small food businesses usually discover surplus at closing time, when it is too late to
discount or donate it.

## The solution

Forecast what is likely to sell, compare that with the stock on the shelf and its expiry
dates, and act on the difference early: mark it down, order less, or offer it to a nearby
charity and track the collection.

### How this differs from inventory software

Inventory software reports what you have. FoodLoop is designed to estimate what you will
*not* sell in time, batch by batch, and to connect that estimate to someone who can use
the food. The inventory layer built so far exists to feed that: stock is held in
expiry-dated batches and every change is recorded.

## Features

| Feature | Status |
|---|---|
| Email sign-in with owner, charity and admin roles | Working |
| Charity verification by an administrator, with a decision record ([how](docs/verification.md)) | Working |
| Admin screens for users, businesses, donation records and reported listings ([what they do](docs/administration.md)) | Working |
| Business profile | Working |
| Products and expiry-dated stock batches | Working |
| Waste, corrections and removal with full movement history | Working |
| Expired and expiring-soon flags (3-day window) | Working |
| Sales CSV import with row-by-row validation and duplicate handling | Working |
| Stock CSV import that can create products and never doubles stock | Working |
| Daily demand forecast per product, chosen by backtest | Working |
| Surplus per stock batch with donate, discount or remove advice | Working |
| Six forecasting methods compared per product, with every method's error shown ([evaluation](docs/model-evaluation.md)) | Working |
| Charity profiles | Working |
| Donation listings with reserved stock, expiry, cancellation and history | Working |
| Rule-based charity matching with reasons and a score breakdown ([how](docs/matching.md)) | Working |
| Optional saved locations, straight-line distance and a travel limit per charity | Working |
| Accept, schedule, collect and complete, with status history ([how](docs/workflow.md)) | Working |
| Dashboard from database records ([definitions](docs/dashboard.md)) | Working |
| Donation analytics by period, for a shop and for the administrator ([definitions](docs/analytics.md)) | Working |
| In-app notifications and collection reminders ([who is told what](docs/notifications.md)) | Working |
| Suggested collection times, each with its reason ([rules](docs/workflow.md#suggested-collection-times)) | Working |
| Structured request logs and a system status screen ([what is logged](docs/monitoring.md)) | Working |
| Password change, limits on password guessing, security headers ([what is and is not covered](docs/security.md)) | Working |
| Email notifications | Planned |
| Automated checks on every push and pull request ([what runs](docs/ci.md)) | Working |

## Architecture

```mermaid
flowchart LR
    Browser --> Web["nginx<br/>React app"]
    Web -->|/api| API["FastAPI<br/>api → services → models"]
    API --> DB[("PostgreSQL")]
```

Details and layer rules: [docs/architecture.md](docs/architecture.md).

## Tech stack

React 19, TypeScript, Vite, Tailwind CSS, Recharts, Axios · Python 3.11, FastAPI, Pydantic,
SQLAlchemy 2, Alembic, pandas, NumPy · PostgreSQL 16 · Pytest, Ruff · Docker Compose.
scikit-learn arrives with the Phase 2 model comparison.

## Database design

ER diagram and table-by-table status: [docs/database.md](docs/database.md).

## AI/ML approach

1. **Cleaning:** one total per product per day; invalid rows are rejected at import. A day
   with no record is treated as unknown, not as zero. Today is ignored until it is over. On a
   day marked **sold out**, demand is estimated from similar days, since sales stopped with
   the stock.
2. **Forecast:** six simple, explainable methods (same-weekday average, recent level times
   weekday pattern, a weekday average that favours recent weeks, a blend of those three,
   the 28-day average and last week's value). Each is tested on the product's own recent
   days, predicting a week at a time from earlier days only, and the one with the lowest
   error is used. The application shows all of them for each product.
3. **Surplus:** expected demand is used up against stock, earliest expiry first. What
   remains when a batch expires is its predicted surplus, rounded down.
4. **Advice:** remove expired stock; offer for donation within 2 days of expiry; otherwise
   discount. Products marked not donatable are never suggested for donation.
5. **Honesty:** with under 14 days of sales no figure is given. Old or patchy history is
   flagged.

The forecasting code in [backend/app/ml](backend/app/ml) works on plain pandas objects and
has no dependency on the API or database.

### Model evaluation (synthetic data only)

Mean absolute error in units per day on the last 12 weeks of each series, which the choice
never saw, averaged over four products and ten simulated years (40 series):

| Model | MAE | RMSE |
|---|---:|---:|
| Recent level times weekday pattern | 3.18 | 3.96 |
| Blend of three weekday methods | 3.20 | 3.98 |
| Gradient boosting (comparison only, not in the application) | 3.23 | 4.02 |
| Weighted weekday average | 3.24 | 4.06 |
| Same-weekday average | 3.26 | 4.06 |
| Last week's value | 4.00 | 5.24 |
| 28-day average | 4.53 | 5.58 |

Choosing the best of the six per product scores 3.19, against 3.31 when only the original
three were available: about 4% lower, better in 60% of series. That is a **small**
improvement on data the same project simulated; nearly all of the gain over a plain average
comes from using the weekday at all. Gradient boosting did not beat the simpler methods and
was left out of the application.

These numbers say nothing about accuracy for a real shop. Sell-out days also pull forecasts
below true demand. Marking them roughly **halves** that under-forecasting on this data (mean
bias -1.30 to -0.71 units a day) but does **not** reduce the typical daily error (4.14 to
4.18), and assumes every sold-out day is marked. Method, per-product results and
limitations: [docs/model-evaluation.md](docs/model-evaluation.md).

## Setup

You need Docker Desktop. Create your configuration:

```powershell
Copy-Item .env.example .env
```

Edit `.env`:

- replace `change-me` in **both** `POSTGRES_PASSWORD` and `DATABASE_URL`;
- set `JWT_SECRET` to a random string of at least 32 characters;
- set `APP_TIMEZONE` to the shop's timezone, for example `Europe/London`.

Start everything (migrations run automatically):

```powershell
docker compose up -d --build --wait
```

- Web app: http://localhost:8080 (set `WEB_PORT` if 8080 is taken)
- API documentation: http://localhost:8000/api/docs

Stop it with `docker compose down`. Adding `-v` also deletes the database.

### Create an administrator

Charities see no donations until an administrator verifies them, and administrators cannot
register through the web. Create the first one on the server (you are asked for a password):

```powershell
docker compose exec backend python -m app.cli create-admin you@example.com "Your Name"
```

Charities that registered before verification existed are marked *pending* and need
approving too.

### Try the whole flow

All sample data is **synthetic**. For stock and sales that are current today, generate them
first (this needs the local Python environment described under Local development):

```powershell
cd backend; .venv\Scripts\python -m app.ml.synthetic --days 180 --out ..\synthetic_sales.csv --stock-out ..\synthetic_stock.csv; cd ..
```

Without Python, use the fixed files in [data/sample](data/sample/README.md) instead; their
dates are in the past, so stock shows as expired and the forecast as out of date.

1. **Create an account** as a shop, café or bakery, and register the business.
2. Under **Stock**, import `synthetic_stock.csv`. The four products are created.
3. Under **Sales**, import `synthetic_sales.csv`.
4. Open **Surplus** and run a forecast. To be sure of seeing surplus, first add a large
   batch under **Stock**, for example 90 yoghurts expiring in six days.
5. Choose **Offer** on a batch marked *Donate*, or **Manage → Offer for donation** on the
   **Stock** screen. The quantity leaves your stock until it is collected or released.
6. Sign out. Create a **charity** account and register an organisation in the same city
   that accepts that food, with any registration number. It shows *waiting for
   verification* and no donations.
7. Sign in as the administrator you created and **Verify** the charity under **Charities**.
8. Sign in as the charity again. The listing appears, with the reasons it matched.
   **Accept** it, then under **My collections** schedule a time and confirm collection.
9. Back as the shop: **Complete** the donation, open its **History**, and check the
   **Dashboard**. **Matches** on any open listing ranks the charities.

To match by distance instead of city, save a location under **Profile** for both the
shop and the charity.

To try moderation, choose **Report a problem** on a listing as the charity, then decide it
under **Reports** as the administrator.

## Local development

Start only the database:

```powershell
docker compose up -d --wait db
```

API (first time: create the environment and install):

```powershell
py -3.11 -m venv backend\.venv
```

```powershell
backend\.venv\Scripts\pip install -r backend\requirements-dev.txt
```

```powershell
backend\.venv\Scripts\alembic -c backend\alembic.ini upgrade head
```

```powershell
backend\.venv\Scripts\uvicorn app.main:app --app-dir backend --reload
```

If the Docker `backend` service is also running, stop it first: both use port 8000.

Web client, in a second terminal (http://localhost:5173):

```powershell
npm --prefix frontend install
```

```powershell
npm --prefix frontend run dev
```

## Tests

Quick run on in-memory SQLite (the row-locking test is skipped):

```powershell
backend\.venv\Scripts\pytest -c backend\pyproject.toml backend
```

Full run on PostgreSQL. The tests **wipe** the database they point at, so use a separate
one. Create it once:

```powershell
docker compose exec db createdb -U foodloop foodloop_test
```

```powershell
$env:TEST_DATABASE_URL = "postgresql+psycopg://foodloop:YOUR_PASSWORD@127.0.0.1:5433/foodloop_test"
```

```powershell
backend\.venv\Scripts\pytest -c backend\pyproject.toml backend
```

Lint and type checks:

```powershell
backend\.venv\Scripts\ruff check backend
```

```powershell
npm --prefix frontend run build
```

### Automated checks

GitHub Actions runs the formatting and lint check, the migrations, the whole test suite on
PostgreSQL, the web client's type check and build, and a start-up of the complete Docker
stack on every push to `main` and every pull request. [What each step proves, and what it
does not](docs/ci.md).

## API

Interactive documentation is generated at `/api/docs`. All paths start with `/api/v1`;
send `Authorization: Bearer <token>` except for register, login and health.

| Method and path | Purpose |
|---|---|
| `POST /auth/register`, `POST /auth/login`, `GET /auth/me` | Accounts |
| `POST /auth/password` | Change the password and sign out other sessions |
| `POST /businesses`, `GET /businesses/me`, `PUT /businesses/me` | Business profile |
| `GET`, `POST /products`; `PUT`, `DELETE /products/{id}` | Products |
| `GET`, `POST /inventory`; `PUT`, `DELETE /inventory/{batch_id}` | Stock batches |
| `POST /inventory/{batch_id}/movements` | Record waste or a correction |
| `GET /inventory/movements` | Movement history |
| `POST /inventory/imports` | Upload a stock CSV (multipart field `file`) |
| `GET /inventory/imports`, `GET /inventory/imports/{id}` | Past stock imports and reports |
| `POST /sales/imports` | Upload a sales CSV (multipart field `file`) |
| `GET /sales/imports`, `GET /sales/imports/{id}` | Past imports and their reports |
| `GET /sales` | Recorded daily sales |
| `PATCH /sales/{id}` | Mark, or unmark, a day the product sold out |
| `POST /forecasts` | Run a forecast over 1 to 14 days |
| `GET /forecasts/latest`, `GET /forecasts/{id}` | Saved forecast runs |
| `POST /charities`, `GET /charities/me`, `PUT /charities/me` | Charity profile, with its registration number |
| `POST /donations` | List part of a batch (reserves the stock) |
| `GET /donations`, `GET /donations/{id}` | A shop's listings and their history |
| `POST /donations/{id}/cancel` | Cancel and return the stock |
| `GET /donations/available` | Open listings this charity can take |
| `GET /donations/{id}/matches` | Ranked charities for a shop's open listing |
| `POST /donations/{id}/accept` | A charity claims a listing |
| `GET /claims` | A charity's current and past claims |
| `POST /claims/{id}/schedule`, `/withdraw`, `/confirm-collection` | The charity's next steps (`id` is the listing) |
| `POST /donations/{id}/mark-collected`, `/complete` | The shop's confirmations |
| `GET /claims/{id}/suggested-times` | When the charity might collect, and why |
| `GET /dashboard` | All dashboard figures for the shop |
| `GET /analytics/donations?days=` | What became of the shop's listings; leave `days` out for all time |
| `GET /admin/analytics/donations?days=` | The same across the platform (administrators) |
| `GET /admin/charities?status=` | Charities and their verification state (administrators) |
| `POST /admin/charities/{id}/verify`, `/reject` | An administrator's decision (`reject` needs a reason) |
| `GET /admin/audit-log` | Record of administrators' decisions |
| `POST /donations/{id}/report` | A charity reports a listing |
| `GET /admin/system` | Traffic, errors and timings since the last start |
| `GET /admin/summary` | Counts of charities and reports waiting |
| `GET /admin/users`, `POST /admin/users/{id}/suspend`, `/restore` | Accounts (`suspend` needs a reason) |
| `GET /admin/businesses` | Shops with their listing counts |
| `GET /admin/donations`, `POST /admin/donations/{id}/remove` | Every listing with its history; take one down |
| `GET /admin/reports`, `POST /admin/reports/{id}/uphold`, `/dismiss` | Review reports |
| `GET /notifications`, `GET /notifications/unread-count` | The user's own messages |
| `POST /notifications/{id}/read`, `/notifications/read-all` | Mark as read |
| `GET /health` | API and database check |

## Screenshots

Taken from a test installation filled with **synthetic** data. The business, charity and
figures are made up.

### Dashboard

![Dashboard with headline figures and two charts](docs/screenshots/dashboard.jpg)

### Donation analytics

![Listing outcomes, waiting times and how long charities had](docs/screenshots/donation-analytics.jpg)

### Surplus prediction

![Predicted surplus per batch with the advised action](docs/screenshots/surplus.jpg)

### Donations

![Donation listings at different stages](docs/screenshots/donations.jpg)

### Notifications

![A charity's notifications, including a reminder and a cancellation](docs/screenshots/notifications.jpg)

### Reported listings

![An administrator reviewing a food safety report](docs/screenshots/admin-reports.jpg)

### Forecast methods compared

![Each method's error for one product, with the one in use marked](docs/screenshots/forecast-models.jpg)

## Demo video

Not recorded yet.

## Limitations

- Notifications appear only inside the application. Nothing is emailed or pushed, so a
  charity that does not open it can still miss same-day food.
- Distance is a straight line, not travel time, and saved locations are not checked
  against addresses. Without a location on both sides, matching falls back to city names
  ([details](docs/matching.md)).
- **Verification is only as good as the administrator's check.** The software compares
  nothing with an official register and never re-checks
  ([details](docs/verification.md)).
- A reported listing stays on offer until an administrator decides, and nothing alerts
  them that a report has arrived ([details](docs/administration.md)).
- A lapsed listing is closed when the application is next used, not at that exact
  moment, because there is no background scheduler yet. Accepted donations are only
  flagged as overdue and wait for a person.
- A whole listing is accepted by one charity; it cannot be split.
- Collection is confirmed by either side alone, with no code or signature.
- On a phone, wide tables have to be scrolled sideways.
- Forecasts use only each product's own sales, by weekday and recent level. They ignore
  holidays, weather, promotions and price.
- Sell-outs hide demand. Only days the shop marks are corrected, and only in part, so
  surplus can still be overstated.
- Surplus assumes stock figures are up to date at the start of the day and that the oldest
  stock sells first. Run late in the day, it counts today's demand a second time.
- A forecast is one number per day; no uncertainty range is shown.
- A wrong import cannot be undone in one step: remove stock batches one by one. Imported
  sales cannot be edited or removed at all, and sales can only arrive by CSV.
- A stock file cannot add two batches with the same product, received date and expiry
  date.
- Sales files need one row per product per day; transaction-level exports must be
  totalled first. Dates must be `YYYY-MM-DD`.
- There is no HTTPS, password reset or two-factor sign-in, and the web client keeps the
  token in `localStorage`. Do not expose this to the public internet yet
  ([security](docs/security.md)).
- One business per owner account, and one timezone per installation.
- The web client has no automated tests yet: CI only proves it type-checks and builds.
- The dashboard has no date filter; [analytics](docs/analytics.md) has fixed periods only,
  with no export or custom range. Charities have neither.
- FoodLoop does not judge food safety. The business remains responsible for what it donates.

## Future improvements

See [docs/roadmap.md](docs/roadmap.md). Still to do: performance work, cloud deployment and
a pilot with a real shop or charity. Email notifications and alerting on failures are also
not built.
