# ADR-0002: Database — SQLite + SQLAlchemy + Alembic

- Status: Accepted
- Date: 2027-01-01

## Context

mybib is a single-instance, single-household app with one administrator, modest write volume and simple deployment requirements on a Raspberry Pi. Backups must be trivial and no additional database container should be required.

Alternatives considered:

- **PostgreSQL:** stronger concurrency and richer types, but an extra service/container, more memory use on a Pi, and more complex backups for no current benefit.
- **Plain text/JSON files:** simple, but weak querying, migrations, and atomicity.

## Decision

Use **SQLite** with a database file stored in the data volume (`/data/mybib.db`), accessed through **SQLAlchemy 2.x** and migrated with **Alembic**.

- SQLite is embedded in the backend container; no extra container is needed.
- Alembic migrations live in `backend/alembic/`, with an initial schema migration (`0001_initial`).
- Migrations run automatically on application startup (`alembic upgrade head`).
- Foreign keys are enabled (`PRAGMA foreign_keys=ON`).
- Backups use the SQLite online backup API (`setup.sh backup`) and are stored as timestamped archives outside the data directory.

## Consequences

- Concurrent writes are limited to one writer; acceptable for the household target and a single admin.
- Postgres can be added later behind SQLAlchemy if requirements change; migration tooling is already in place.
- The database file and cover/data directory must live on persistent storage (`/data` volume).
