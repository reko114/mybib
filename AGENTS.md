# AGENTS.md

## Project state
- Planning stage only: repo contains `README.md`, `PLAN.md`, `LICENSE`, `.gitignore`. No code, build, tests, CI, or ADRs exist yet (M1 skeleton in `PLAN.md` is pending).
- Do not invent commands or tooling; update this file once the skeleton adds real scripts/manifests.
- `PLAN.md` (German) is the source for roadmap, rough data model, open decisions, and planned ADRs. Read it before architectural changes.

## Conventions
- License: EUPL-1.2 (`LICENSE`); only add compatible dependencies/assets.
- Languages: UI strings in **German and English** (both required); code, commit messages, and ADRs in **English**; `README.md` and `PLAN.md` in **German**.
- Record decisions as English ADRs in `docs/adr/`, numbering per `PLAN.md` section 9.
- Never commit `.env` or `.env.*`; when adding config vars, add them to a committed `.env.example` (the only allowed `.env*` file in `.gitignore`).

## Target architecture & constraints (from user + PLAN.md)
- Self-hosted web app to manage physical media (books, DVDs, Blu-rays, CDs, games, ...) and check resale prices on multiple platforms; must run on a Raspberry Pi.
- Backend runs in Docker; single image `ghcr.io/reko114/mybib`, multi-arch `linux/amd64` + `linux/arm64` (Pi primary arch is arm64; armv7 optional), published via GitHub Actions to ghcr.
- Proposed stack, **not yet fixed** until ADRs exist: Python + FastAPI, SQLite + SQLAlchemy/Alembic, TypeScript frontend with de/en i18n served by the same container as the API.
- Price checks: one adapter per platform; prefer official APIs; respect platform ToS/robots; no auto-buying (non-goal).

## Installer contract (`setup.sh`)
- Must stay a **single** Bash script in repo root and support at least `install`, `update`, `rollback`, `status`, `logs`, `backup`, `restore`, `uninstall [--purge]`.
- Must install Docker if missing and be idempotent.
- Installed state/config lives under `/opt/mybib` (`data/`, `config/.env`, state file); keep previous image versions for rollback and auto-rollback if the post-update healthcheck fails.
