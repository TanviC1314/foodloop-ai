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
| `sales` | Daily quantity sold per product | Implemented |
| `forecast_runs` | One forecast request: date and period | Implemented |
| `forecasts` | Demand, surplus and error per product in a run | Implemented |
| `forecast_batches` | Surplus, action and reason per stock batch | Implemented |
| `charities` | Partner profile, capacity, storage, collection hours | Designed |
| `charity_categories` | Food categories a charity accepts | Designed |
| `donation_listings` | A quantity of one batch offered for collection | Designed |
| `donation_requests` | A charity's match with or claim on a listing | Designed |
| `collection_schedules` | Agreed pickup time | Designed |
| `donation_status_history` | Every status change: who, when, why | Designed |
| `notifications` | In-app messages per user | Designed |
| `audit_logs` | Administrative actions | Designed |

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
    users ||--o{ audit_logs : performs

    users {
        int id PK
        string email UK
        string password_hash
        string full_name
        enum role
        bool is_active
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
```

Tables without a column block above are specified when their migration is written.

## Integrity rules

- Quantities and prices use `NUMERIC`, never floating point.
- `inventory_batches.quantity >= 0` and `expiry_date >= received_date` are check
  constraints.
- Product names are unique per business, ignoring case, among non-archived products.
- Movements are never updated or deleted by the application.
- `sales (product_id, sale_date)` is unique, and quantities and prices cannot be negative.
- Planned: a partial unique index so a listing has at most one accepted request.
