# ADR-0006: Container image, registry and versioning

- Status: Accepted
- Date: 2027-01-01

## Context

Users should be able to pull a ready-to-run image for both server (amd64) and Raspberry Pi (arm64), with reproducible builds and version tags that support rollback.

## Decision

- Publish the image to **GHCR** as `ghcr.io/reko114/mybib`.
- Multi-architecture builds for `linux/amd64` and `linux/arm64` via GitHub Actions using Docker Buildx/BuildKit. armv7 is not part of the first draft (optional later).
- Multi-stage `docker/Dockerfile`:
  1. `node:26-alpine` builds the SvelteKit static frontend (`npm ci && npm run build`);
  2. `python:3.14-slim` installs the FastAPI backend, copies the frontend build to `/app/static`, runs as non-root user `mybib` (uid `10001`).
- Runtime contract: port `8000`, data volume `/data`, `MYBIB_DATA_DIR=/data`, `MYBIB_STATIC_DIR=/app/static`, healthcheck against `GET /api/health`.
- Tags: semver release tags (`vX.Y.Z` -> `X.Y.Z`), `main`/branch tags, and commit SHA from the metadata action. `latest` is intentionally not used by CI for rollback safety; `setup.sh` accepts explicit tags/images.
- Image and assets must remain licence-compatible with EUPL-1.2.

## Consequences

- No Node.js or build tools in the runtime image.
- The frontend is built without external runtime resources (system fonts only, no CDN).
- Release discipline: breaking schema changes require Alembic migrations that work on a fresh start and upgrade an existing `/data/mybib.db`.
