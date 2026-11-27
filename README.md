# FoodLoop AI

Food surplus prediction and redistribution for small shops, cafés, bakeries and grocers.

> **Status: Phase 1 in progress.** Accounts, business profiles, expiry-aware inventory and
> sales CSV import work today. Forecasting, donations, matching and the dashboard are not
> built yet. The [roadmap](docs/roadmap.md) is the source of truth.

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
| Email sign-in with owner, charity and admin roles | Working (screens for owners only) |
| Business profile | Working |
| Products and expiry-dated stock batches | Working |
| Waste, corrections and removal with full movement history | Working |
| Expired and expiring-soon flags (3-day window) | Working |
| Sales CSV import with row-by-row validation and duplicate handling | Working |
| Stock CSV import | Planned |
| Demand forecast and surplus estimate | Planned |
| Donation listings, charity matching and workflow | Planned |
| Dashboard and notifications | Planned |

## Architecture

```mermaid
flowchart LR
    Browser --> Web["nginx<br/>React app"]
    Web -->|/api| API["FastAPI<br/>api → services → models"]
    API --> DB[("PostgreSQL")]
```

Details and layer rules: [docs/architecture.md](docs/architecture.md).

## Tech stack

React 19, TypeScript, Vite, Tailwind CSS, Axios · Python 3.11, FastAPI, Pydantic,
SQLAlchemy 2, Alembic · PostgreSQL 16 · Pytest, Ruff · Docker Compose.
Pandas, NumPy, scikit-learn and Recharts arrive with forecasting and the dashboard.

## Database design

ER diagram and table-by-table status: [docs/database.md](docs/database.md).

## AI/ML approach (planned, not implemented)

1. A day-of-week-aware baseline forecast of daily demand per product.
2. Time-based backtesting with MAE and RMSE; a gradient-boosted model is adopted only if
   it beats the baseline.
3. Surplus per batch: consume forecast demand earliest-expiry first; whatever remains at
   expiry is surplus.
4. Development data will be synthetic and labelled as such.

**Model evaluation:** no model exists yet, so no accuracy is claimed.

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

### Try the first feature

1. Choose **Create a shop account**, then register your business.
2. Under **Products**, add a product.
3. Under **Stock**, add a batch that expires in two days. It is flagged for attention.
4. Choose **Manage** and throw away more than you have: the change is refused.
5. Record a smaller amount and check **History**.

### Try the sales import

Add the four products listed in [data/sample](data/sample/README.md), then upload
`sales_synthetic.csv` and `sales_with_errors.csv` under **Sales**. The data is synthetic.

An import saves every valid new row and reports the others by line number. A product and
day that is already recorded is never overwritten. Imports are history only: they do not
reduce current stock, which you maintain on the **Stock** screen.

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

## API

Interactive documentation is generated at `/api/docs`. All paths start with `/api/v1`;
send `Authorization: Bearer <token>` except for register, login and health.

| Method and path | Purpose |
|---|---|
| `POST /auth/register`, `POST /auth/login`, `GET /auth/me` | Accounts |
| `POST /businesses`, `GET /businesses/me`, `PUT /businesses/me` | Business profile |
| `GET`, `POST /products`; `PUT`, `DELETE /products/{id}` | Products |
| `GET`, `POST /inventory`; `PUT`, `DELETE /inventory/{batch_id}` | Stock batches |
| `POST /inventory/{batch_id}/movements` | Record waste or a correction |
| `GET /inventory/movements` | Movement history |
| `POST /sales/imports` | Upload a sales CSV (multipart field `file`) |
| `GET /sales/imports`, `GET /sales/imports/{id}` | Past imports and their reports |
| `GET /sales` | Recorded daily sales |
| `GET /health` | API and database check |

## Screenshots

To be added with the dashboard.

## Demo video

To be added when the Phase 1 workflow is complete.

## Limitations

- Phase 1 is incomplete: there is no prediction or donation functionality yet.
- A wrong import cannot yet be undone or edited, and sales can only arrive by CSV.
- Sales files need one row per product per day; transaction-level exports must be
  totalled first. Dates must be `YYYY-MM-DD`.
- Sign-in has no password reset, refresh tokens or rate limiting, and the web client keeps
  the token in `localStorage`. Do not expose this to the public internet yet.
- One business per owner account, and one timezone per installation.
- The business profile can be edited through the API but has no edit screen yet.
- The web client has no automated tests yet.
- FoodLoop does not judge food safety. The business remains responsible for what it donates.

## Future improvements

See [docs/roadmap.md](docs/roadmap.md): better forecasting, distance-aware matching,
notifications, CI, monitoring, deployment and a pilot with a real shop or charity.
