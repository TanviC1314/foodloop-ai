# Roadmap

Boxes are ticked only when the work is implemented and tested.

## Phase 1: core MVP

- [x] Authentication, roles and business profile (`feat: add authentication and business profile API`)
- [x] Products, stock batches and movement history (`feat: add inventory management API`)
- [x] Web client for sign-in and inventory (`feat: add inventory web client`)
- [x] Docker Compose setup (`chore: add Docker Compose setup`)
- [x] Sales records and CSV import with a sample file (`feat: implement sales CSV import`)
- [x] Stock CSV import, also asked for in the brief (`feat: add stock CSV import`)
- [x] Labelled synthetic data generator (`feat: add synthetic sales generator`)
- [x] Baseline demand forecast with time-based evaluation (`feat: add demand forecast baseline`)
- [x] Batch-level surplus and expiry risk (`feat: add surplus prediction`)
- [x] Charity profiles and donation listings (`feat: add charity profiles and donation listings`)
- [x] Charity matching with explanations (`feat: create donation matching service`)
- [x] Acceptance, scheduling, status history (`feat: add donation workflow`)
- [x] Dashboard from database data (`feat: add dashboard`)

## Phase 2: intelligence and optimisation

- [x] In-app notifications and collection reminders (`feat: add in-app notifications`)
- [x] Better forecasting models, compared and evaluated against the baselines (`feat: compare more forecasting models`)
- [x] Correct forecasts for days when stock sold out (`feat: allow for sold-out days in forecasts`)
- [x] More advanced donation matching (`feat: match on capacity and track record`)
- [x] Geolocation and distance calculations (`feat: match charities by distance`)
- [x] Collection time recommendations (`feat: suggest collection times`)
- [x] Donation analytics (`feat: add donation analytics`)
- [x] Improved validation and error handling (`fix: refuse bad input with an explanation`)
- [x] Charity verification by an administrator, with an audit log (`feat: add charity verification`)
- [x] Remaining admin views: users, businesses, records and reported listings (`feat: add account moderation and listing reports`)

## Phase 3: production readiness

- [x] CI with GitHub Actions (`ci: run checks on GitHub Actions`; [what runs](ci.md))
- [x] Logging and monitoring (`feat: add request logging and a system screen`; [what is logged](monitoring.md))
- [x] Authentication hardening (`feat: harden sign-in`; [what is still missing](security.md))
- [ ] Performance
- [ ] Cloud deployment
- [ ] Pilot with a real shop or charity
- [ ] Documented limitations: kept up to date as features land
