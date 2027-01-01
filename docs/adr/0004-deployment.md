# ADR-0004: Deployment, installer and rollback strategy

- Status: Accepted
- Date: 2027-01-01

## Context

The app must run on Linux (x86_64) and a Raspberry Pi (arm64 primary) using Docker. Operators need a low-maintenance way to install, update, roll back, back up and remove the service, including on machines where Docker is not installed yet.

## Decision

Use a **single container** with a **single Bash installer** (`setup.sh` in repo root) and state under `/opt/mybib`:

- `setup.sh` supports at least: `install`, `update [version|image]`, `rollback`, `status`, `logs`, `backup`, `restore [archive]`, `uninstall [--purge]`.
- `install` detects and installs Docker via the system package manager if missing, creates `/opt/mybib/{data,config,backups}`, writes `config/.env` from `.env.example` with a generated admin password (mode `0600`), pulls the image and starts the container with a healthcheck.
- Container data is a bind mount: `/opt/mybib/data:/data` (owned by uid/gid `10001`), config via `--env-file /opt/mybib/config/.env`, published on `MYBIB_HOST_PORT` (default `8080` -> container `8000`).
- State is stored in `/opt/mybib/state` (`current=<image>`, `previous=<image>`) and `/opt/mybib/history` (last 5 images).
- `update` runs the new image, waits for `/api/health` via the container healthcheck; on failure it automatically restarts the previous image and records a rollback. Previous images are kept for `rollback`.
- `backup` creates a consistent SQLite backup plus data archive under `/opt/mybib/backups`; `restore` stops the container, replaces `/opt/mybib/data` from the archive, and restarts the current image.
- HTTPS/TLS is not handled by the container; see ADR-0007 and `docs/reverse-proxy.md`.

## Consequences

- `setup.sh` is idempotent; re-running `install` on a running, matching image is a no-op.
- The installer must run as root (for package management and `/opt/mybib`).
- The Pi image/registration smoke test on real hardware remains an operational task for a later milestone.
- `setup.sh` must stay a single file with no extra scripts outside it.
