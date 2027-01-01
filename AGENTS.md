# AGENTS.md

## Project state
- First working draft exists: `backend/` (FastAPI + SQLAlchemy/Alembic), `frontend/` (SvelteKit static SPA), `docker/Dockerfile`, `setup.sh`, `.github/workflows/ci.yml`, tests, `.env.example`, `docs/adr/` (ADRs 0001–0015), `docs/reverse-proxy.md`.
- M1 skeleton is implemented as a draft; M3/M4 are partially implemented (list view with cover thumbnails, CRUD/search/filter, cover upload/replace/remove, CSV import, ISBN camera scan + metadata lookup, media types incl. manga/map, statuses incl. forsale/sold/lent/disposed, origin/owner with suggestions, sale fields for sold items, manual price check, price history, auth + passkeys, settings with check interval in days 1..30). Loans, scheduled checks, armv7 images and Raspberry Pi real-hardware tests are still open.
- `PLAN.md` (German) is the source for roadmap, rough data model, open decisions, and ADRs. Read it before architectural changes.

## Commands (real, tested)
- Backend (from `backend/`): create venv, `pip install -e ".[dev]"`, run `pytest -q`, `ruff check app tests`.
- Local backend run: set `MYBIB_ADMIN_PASSWORD`, `MYBIB_PUBLIC_URL`, `MYBIB_DATA_DIR`; `uvicorn app.main:app --host 127.0.0.1 --port 8000` (serves built `frontend/build` if present).
- Frontend (from `frontend/`): `npm install`, `npm run dev` (Vite dev server, proxies `/api` to `:8000`), `npm run check`, `npm run build`.
- Docker: `docker build -f docker/Dockerfile -t ghcr.io/reko114/mybib:local .` (tested in sandbox with Docker 29 on arm64; `setup.sh install/update/rollback/status/backup/restore/uninstall` tested with the local image under `/opt/mybib`, cleaned up afterwards).
- Installer: `setup.sh` commands `install`, `update`, `rollback`, `status`, `logs`, `backup`, `restore`, `uninstall [--purge]` (tested with Docker on arm64; `bash -n setup.sh` passes).

## Conventions
- License: EUPL-1.2 (`LICENSE`); only add compatible dependencies/assets.
- Languages: UI strings in **German and English** (both required; `frontend/src/lib/i18n.ts`); code, commit messages, and ADRs in **English**; `README.md`, `PLAN.md`, and operator docs (`docs/reverse-proxy.md`) in **German**.
- Record decisions as English ADRs in `docs/adr/`, numbering per `PLAN.md` section 9.
- Never commit `.env` or `.env.*`; when adding config vars, add them to `.env.example` (the only allowed `.env*` file in `.gitignore`).
- **No external runtime resources** (fonts, CDNs, remote scripts/icons/analytics): use the system font stack, bundle all assets locally, serve from the same container. CI greps built HTML/CSS for external URLs.

## Architecture & constraints (from user + PLAN.md)
- Self-hosted web app to manage physical media (books, DVDs, Blu-rays, CDs, games, ...) and check resale prices; must run on a Raspberry Pi.
- Single container image `ghcr.io/reko114/mybib`, multi-arch `linux/amd64` + `linux/arm64` (armv7 optional, not in first draft), published via GitHub Actions to ghcr.
- Backend: Python 3.12+ (container uses 3.14) + FastAPI, SQLAlchemy 2 + Alembic, SQLite in `/data`; static frontend served by FastAPI (ADR-0001, ADR-0002, ADR-0004, ADR-0006).
- Frontend: TypeScript + SvelteKit 3 (Svelte 5) with `adapter-static` SPA (`fallback: index.html`), built in `frontend/build`; path alias `#lib/*` (package imports + tsconfig paths); `@simplewebauthn/browser` for passkeys. No SSR, no external runtime resources (ADR-0003).
- Auth: single-admin (no multi-user); password from `MYBIB_ADMIN_PASSWORD` in `.env` (required, app refuses to start without it); WebAuthn passkeys stored in SQLite (`Passkey`), sessions are opaque tokens hashed in SQLite with HttpOnly/SameSite=Lax cookie (`Secure` when `MYBIB_PUBLIC_URL` is https); CSRF defence via `X-Requested-With: mybib` header on unsafe `/api` requests; `MYBIB_PUBLIC_URL` drives WebAuthn RP-ID/origin. HTTPS/TLS is reverse-proxy only and documented in `docs/reverse-proxy.md` (ADR-0007).
- Price checks (ADR-0014 supersedes the search-based lookup): `rebuy` reads only the product page stored in `Item.rebuy_url` via plain HTTP and verifies the EAN; `momox` queries the undocumented `api.momox.de` offer endpoint by EAN with the web app's public token, without cookies and without a readable robots.txt (explicit exception, ADR-0015; testing only, at the user's own risk). Never bypass a Cloudflare challenge; HTTP 401/403/429 pauses for at least a day. The user-run bookmarklet in `frontend/src/lib/momox.ts` feeding `/momox` is the fallback. Statuses: `ok`, `no_results` (not bought), `no_link`, `error`, `disabled`.
- Price checks: initial platforms `rebuy` (rebuy.de) and `momox` (momox.at) in `backend/app/adapters/`; one adapter per platform behind `PriceAdapter`; prefer official APIs, respect ToS/robots, fail soft, no auto-buying; manual check via `POST /api/items/{id}/prices/check`, snapshots in `PriceSnapshot`; check interval is stored in days (`price_check_interval_days`, min 1, default 1, max 30; legacy minutes setting converted on read) (ADR-0005).
- Media types: book, dvd, bluray, cd, game, manga, map (Karte), other; statuses: owned, wishlist, forsale (zu verkaufen), sold (verkauft), lent, disposed (entsorgt). Inventory list uses a list/table layout with cover thumbnails; add/import panels hide the existing list while open and include a "Zur Mediathek wechseln" button. German UI uses gender-inclusive labels (Autor:in, Eigentümer:in, Käufer:in).
- Extra item fields (ADR-0011): `source` (Herkunft) and `owner` (Eigentümer:in) free text with suggestions from `GET /api/items/suggestions` (datalist in ItemForm); sale fields `sale_price`, `sale_date`, `buyer`, `invoice_number` shown when status is `sold` and displayed on detail if sold/any set; migration `0003_item_extra_fields`. Default list filter hides `sold` and `disposed` unless `include_archived=true` or an explicit `status` filter (filtering `sold`/`disposed` bypasses the default); UI checkbox "Verkaufte und entsorgte Medien anzeigen".
- Covers & CSV import (ADR-0010): `data/covers/<id>-<uuid>.<ext>`; `POST/DELETE/GET /api/items/{id}/cover` (auth, max 5 MB, magic-byte check JPEG/PNG/WebP/GIF); `ItemRead.cover_url`; `POST /api/items/import/csv` (auth, UTF-8, max 5 MB, semicolon/comma/tab detected from header, German/English headers and values, `{imported, failed, errors}`). Migration `0002_item_cover` adds `items.cover_filename`; upload requires `python-multipart`.
- ISBN camera scan: `frontend/src/lib/IsbnScanner.svelte` uses `@zxing/browser` + `@zxing/library` via dynamic import (EAN/UPC, HTTPS or localhost required); metadata lookup `GET /api/metadata/isbn/{isbn}` (auth) validates ISBN-10/13 (invalid -> 400) and is ISBN-only (no title search); tries Open Library, DNB SRU/OAI-DC, Google Books, MusicBrainz fail-soft (8 s per request; none found -> 404); fills the add form (ADR-0009).

## Installer contract (`setup.sh`)
- Must stay a **single** Bash script in repo root and support at least `install`, `update`, `rollback`, `status`, `logs`, `backup`, `restore`, `uninstall [--purge]`.
- Must install Docker if missing and be idempotent.
- Installed state/config lives under `/opt/mybib` (`data/` owned by uid/gid 10001, `config/.env` mode 0600, `state`, `history`, `backups/`); keep previous image versions for rollback and auto-rollback if the post-update healthcheck fails.
