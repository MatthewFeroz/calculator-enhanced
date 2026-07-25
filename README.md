# Module 12 - Calculator Enhanced

FastAPI calculator API extended with user registration/login and authenticated
calculation history.

This project builds on the tested Module 11 SQLAlchemy data layer and exposes
the Module 12 REST routes:

- `POST /auth/register` creates a user account.
- `POST /auth/login` accepts JSON credentials and returns a bearer token.
- `POST /auth/token` accepts OAuth2 form credentials for Swagger's Authorize
  button.
- `GET /auth/me` returns the authenticated account.
- `POST /calculations` adds a calculation for the current user.
- `GET /calculations` browses the current user's calculation history.
- `GET /calculations/{id}` reads one calculation.
- `PUT /calculations/{id}` edits inputs and can change the operation type.
- `DELETE /calculations/{id}` deletes one calculation.

The legacy two-number browser calculator and `/add`, `/subtract`, `/multiply`,
and `/divide` endpoints are kept so earlier module behavior continues to work.

## Module 12 Fix

The video transcript points out a bug in the reference implementation: updating a
calculation changes inputs but not the calculation type. This project fixes that
by validating `CalculationUpdate.type`, writing the changed discriminator through
SQLAlchemy, and recomputing `result` from the stored type and inputs.

## Project Structure

```text
app/
|-- auth/                  # Bearer-token dependencies and token helpers
|-- calculations/          # Operation enum, parsing, validation, compute logic
|-- database.py            # SQLAlchemy engine, sessions, shared Base
|-- database_init.py       # Create-if-missing table initialization
|-- models/                # User and polymorphic Calculation ORM models
|-- routers/               # Auth and calculation REST routes
|-- schemas/               # Pydantic request/response models
|-- services/              # Route-independent user and calculation logic
|-- operations/            # Legacy two-number arithmetic endpoints
`-- security.py            # bcrypt hash and verify helpers
tests/
|-- unit/
|-- integration/
`-- e2e/
```

## Run Locally

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
playwright install chromium
python main.py
```

Open:

- App: <http://localhost:8000>
- API docs: <http://localhost:8000/docs>
- Health: <http://localhost:8000/health>

## Run with Docker Compose

```bash
docker compose up --build
```

Compose starts:

- FastAPI app on <http://localhost:8000>
- PostgreSQL on `localhost:5432`
- pgAdmin on <http://localhost:5050> with `admin@example.com` / `admin`

## Test

Run the non-PostgreSQL tests:

```bash
pytest -m "not postgres"
```

Run the complete suite with a disposable PostgreSQL database:

```bash
docker run --rm --detach --name calculator-enhanced-test-db \
  --publish 5433:5432 \
  --env POSTGRES_USER=postgres \
  --env POSTGRES_PASSWORD=postgres \
  --env POSTGRES_DB=calculator_test \
  postgres:17

TEST_DATABASE_URL="postgresql+psycopg2://postgres:postgres@localhost:5433/calculator_test" pytest
docker stop calculator-enhanced-test-db
```

Current local verification: `123 passed`, 95% coverage.

## Submission Notes

The important learning path for Module 12 is tracing a request through the
route, Pydantic schema, service layer, SQLAlchemy model, database commit, and
response schema. The authenticated calculation routes use the token's user ID as
the owner, so clients cannot create or read calculations for another account.
