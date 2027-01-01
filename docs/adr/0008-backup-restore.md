# ADR-0008: Backup and restore

- Status: Accepted
- Date: 2027-01-01

## Context

The user's media library, passkeys and price history live in SQLite plus the data directory. Backups must be consistent while the container runs and easy to restore.

## Decision

- `setup.sh backup` creates a consistent snapshot using the **SQLite online backup API** executed inside the running container (`python -c "sqlite3.Connection.backup(...)"`), then combines it with the remaining data directory contents into a timestamped `.tar.gz` under `/opt/mybib/backups/`.
- WAL/journal files and the temporary backup file are excluded from the tar archive; the archive contains a standalone consistent `mybib.db`.
- `setup.sh restore [archive]` validates the archive, removes the current data directory contents, extracts the archive into `/opt/mybib/data`, fixes ownership (`10001:10001`) and restarts the container with the recorded current image, waiting for the healthcheck.
- Backups are local on the host by default; operators are responsible for copying them off-host.
- Configuration (`/opt/mybib/config/.env`) is **not** part of the data backup because it contains secrets; restoring on another host requires copying `.env` separately.
- Schema migrations are applied automatically on startup and keep the database consistent with the running image.

## Consequences

- Backups can run without stopping the container.
- Restoring an older schema may require a matching older image (use `setup.sh rollback` or pass the image in state); this is documented behaviour for the draft.
- Backup retention is left to the operator (no automatic deletion in the first draft).
