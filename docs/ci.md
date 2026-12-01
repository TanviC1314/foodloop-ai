# Continuous integration

`.github/workflows/ci.yml` runs on every push to `main` and every pull request. A newer push
to the same branch cancels the older run. The workflow can only read the repository and uses
no secrets: the database password and signing key it needs are made up for each run.

## Jobs

| Job | Steps | What it proves |
|---|---|---|
| **Backend** | `ruff format --check`, `ruff check` | Code is formatted and free of the lint errors in `pyproject.toml` |
| | Migrations on an empty PostgreSQL 16 | Every migration applies in order; `alembic check` finds no difference from the models; downgrade to nothing and upgrade again both work |
| | `pytest` on PostgreSQL 16 | All tests pass, including the row-lock tests that are skipped on SQLite |
| **Frontend** | `npm ci`, `npm run build` | The lock file installs, TypeScript compiles, and Vite builds |
| **Stack** (after the other two) | `docker compose up --build --wait`, then request `/` and `/api/v1/health` through the web server | Both Dockerfiles build, migrations run on start, and the proxy reaches the API |

The migration step exists because the tests create their tables from the models and never
run the migrations. Without it, a migration that fails or forgets a check constraint would
go unnoticed until deployment.

## What it does not do

- It does not test the web client. There are no frontend tests yet.
- It does not check formatting of the web client's code.
- It does not scan dependencies for known vulnerabilities, or the code for security flaws.
- It does not deploy anything.
- Migrations are tested on an empty database, not on one with data in it.
- Actions are pinned to a major version (`@v7`), not to a commit, so a compromised release
  of an action would be picked up automatically.

## Running the same checks yourself

See **Tests** in the [README](../README.md#tests). The only difference is the database
password and the way the test database is created.

## Branch protection

CI reports a result but cannot stop a push to `main`. To make a failing check block merging,
turn on a branch protection rule in the repository settings on GitHub and require the three
checks. That setting belongs to the repository owner and is not made by this code.
