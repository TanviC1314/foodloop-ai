# Database design

PostgreSQL, managed by Alembic migrations (`backend/alembic/versions`).

Migrations are added with the feature that uses the tables. **Implemented** means a
migration exists. **Designed** means the table is planned and may still change.

| Table | Purpose | Status |
|---|---|---|
| `users` | Accounts and role (`owner`, `charity`, `admin`) | Implemented |
| `businesses` | One per owner | Implemented |
| `products` | Catalogue entry per business | Implemented |
| `inventory_batches` | Stock with a quantity and expiry date | Implemented |
| `inventory_movements` | Append-only stock history | Implemented |
| `sales_imports` | One row per uploaded CSV with its error report | Implemented |
| `stock_imports` | The same for stock files, plus the products created | Implemented |
| `sales` | Daily quantity sold per product, and whether it sold out | Implemented |
| `forecast_runs` | One forecast request: date and period | Implemented |
| `forecasts` | Demand, surplus and error per product in a run | Implemented |
| `forecast_batches` | Surplus, action and reason per stock batch | Implemented |
| `charities` | Partner profile, capacity, storage, collection hours | Implemented |
| `charity_categories` | Food categories a charity accepts | Implemented |
| `donation_listings` | A quantity of one batch offered for collection | Implemented |
| `donation_requests` | A charity's claim on a listing (matches are computed, not stored) | Implemented |
| `collection_schedules` | Agreed pickup time | Implemented |
| `donation_status_history` | Every status change: who, when, why | Implemented |
| `notifications` | In-app messages per user | Implemented |
| `audit_logs` | Administrators' decisions, and charities' resubmissions | Implemented |
| `listing_reports` | A charity's complaint about a listing, and the decision on it | Implemented |

## ER diagram

```mermaid
erDiagram
    users ||--o| businesses : owns
    users ||--o| charities : manages
    businesses ||--o{ products : stocks
    products ||--o{ inventory_batches : "held as"
    inventory_batches ||--o{ inventory_movements : "changed by"
    users ||--o{ inventory_movements : records

    businesses ||--o{ sales_imports : uploads
    sales_imports ||--o{ sales : creates
    businesses ||--o{ stock_imports : uploads
    products ||--o{ sales : "sold as"
    businesses ||--o{ forecast_runs : requests
    forecast_runs ||--o{ forecasts : contains
    products ||--o{ forecasts : predicts
    forecasts ||--o{ forecast_batches : assesses
    inventory_batches ||--o{ forecast_batches : "assessed in"

    charities ||--o{ charity_categories : accepts
    businesses ||--o{ donation_listings : publishes
    inventory_batches ||--o{ donation_listings : "offered in"
    donation_listings ||--o{ donation_requests : receives
    charities ||--o{ donation_requests : makes
    donation_requests ||--o| collection_schedules : books
    donation_listings ||--o{ donation_status_history : logs
    users ||--o{ notifications : receives
    donation_listings ||--o{ notifications : concerns
    users ||--o{ audit_logs : performs
    donation_listings ||--o{ listing_reports : "reported in"
    charities ||--o{ listing_reports : files

    users {
        int id PK
        string email UK
        string password_hash
        string full_name
        enum role
        bool is_active
        int token_version
    }
    businesses {
        int id PK
        int owner_id FK, UK
        string name
        enum business_type
        string address
        string city
        float latitude
        float longitude
    }
    products {
        int id PK
        int business_id FK
        string name
        enum category
        enum unit
        decimal unit_price
        enum storage
        bool is_donatable
        bool is_archived
    }
    inventory_batches {
        int id PK
        int product_id FK
        decimal quantity
        date received_date
        date expiry_date
        datetime removed_at
    }
    inventory_movements {
        int id PK
        int batch_id FK
        int user_id FK
        enum movement_type
        decimal quantity_delta
        decimal quantity_after
        string reason
        datetime created_at
    }
    sales_imports {
        int id PK
        int business_id FK
        int uploaded_by FK
        string filename
        int rows_total
        int rows_imported
        int rows_duplicate
        int rows_rejected
        json issues
    }
    sales {
        int id PK
        int product_id FK
        int import_id FK
        date sale_date
        decimal quantity
        decimal unit_price
    }
    forecast_runs {
        int id PK
        int business_id FK
        int created_by FK
        date as_of
        int horizon_days
    }
    forecasts {
        int id PK
        int run_id FK
        int product_id FK
        enum status
        string model_name
        float mae
        decimal predicted_demand
        decimal predicted_surplus
    }
    forecast_batches {
        int id PK
        int forecast_id FK
        int batch_id FK
        decimal quantity
        decimal predicted_surplus
        enum action
        string reason
    }
    donation_listings {
        int id PK
        int business_id FK
        int batch_id FK
        decimal quantity
        enum status
        datetime pickup_from
        datetime pickup_until
    }
    charities {
        int id PK
        int user_id FK, UK
        string name
        string registration_number
        enum verification_status
        string verification_note
        datetime verification_decided_at
        string city
        float latitude
        float longitude
        int max_travel_km
        bool has_refrigeration
        bool has_freezer
        time collect_from
        time collect_until
        int max_collections_per_day
    }
    donation_requests {
        int id PK
        int listing_id FK
        int charity_id FK
        int requested_by FK
        enum status
        int match_score
        string closing_note
    }
    collection_schedules {
        int id PK
        int request_id FK, UK
        datetime scheduled_at
        string collector_name
        datetime reminder_sent_at
    }
    audit_logs {
        int id PK
        int actor_id FK
        enum action
        string target_type
        int target_id
        string detail
        datetime created_at
    }
    listing_reports {
        int id PK
        int listing_id FK
        int charity_id FK
        int reported_by FK
        enum reason
        string details
        enum status
        string resolution_note
        int resolved_by FK
        datetime resolved_at
        datetime created_at
    }
    notifications {
        int id PK
        int user_id FK
        int listing_id FK "empty for decisions about a charity"
        enum type
        string title
        string body
        datetime read_at
        datetime created_at
    }
    donation_status_history {
        int id PK
        int listing_id FK
        enum from_status
        enum to_status
        int changed_by FK
        string note
        datetime created_at
    }
```

Tables without a column block above are specified when their migration is written.

## Integrity rules

- Quantities and prices use `NUMERIC`, never floating point.
- `inventory_batches.quantity >= 0` and `expiry_date >= received_date` are check
  constraints.
- Product names are unique per business, ignoring case, among non-archived products.
- Movements are never updated or deleted by the application.
- `sales (product_id, sale_date)` is unique, and quantities and prices cannot be negative.
- Listing a donation moves the quantity out of its batch in the same transaction, with
  the batch row locked, so the same food cannot be promised twice.
- A listing's quantity is positive and its pickup window ends after it starts.
- A partial unique index allows at most one active claim per listing.
- A charity can report a listing once (unique on listing and charity).
- A collection reminder is recorded on the schedule, locked while sending, so it is sent
  once per booked time.
