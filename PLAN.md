# mybib – Projektplan

> Grober Plan und Roadmap. Wird laufend aktualisiert; Detailentscheidungen landen als ADRs in `docs/adr/` (englisch).

## 1. Ziel

Selbst gehostete Web-Anwendung zur Verwaltung physischer Medien (Bücher, DVDs, Blu-rays, CDs, Spiele, …) inklusive Prüfung von Verkaufspreisen auf verschiedenen Plattformen. Betrieb im Docker-Container, später auch auf einem Raspberry Pi. Ein einzelnes `setup.sh` installiert, aktualisiert und rollt zurück.

## 2. Rahmenbedingungen & Konventionen

- **Betrieb:** self-hosted, Single-Instance/Haushalt, kein SaaS, keine Telemetrie
- **Zielplattformen:** Linux x86_64 (Entwicklung/Server), Raspberry Pi (primär arm64, optional armv7)
- **Deployment:** Docker; Image auf `ghcr.io/reko114/mybib` (Multi-Arch: amd64 + arm64)
- **Installer:** einzelnes `setup.sh` im Repo-Root (install / update / rollback / status / logs / backup / restore / uninstall), installiert Docker falls nötig
- **Sprachen:** App/UI Deutsch + Englisch; Code, Commits und ADRs auf Englisch; README auf Deutsch
- **Lizenz:** EUPL-1.2
- **Konfiguration:** `.env` (nicht committed; `.env.example` als Vorlage), Secrets nie im Image
- **Repo:** öffentlich, Entwicklung auf `main`, Releases über Version-Tags (SemVer)

## 3. Vorgeschlagener Technik-Stack (vorläufig, per ADR zu bestätigen)

| Bereich | Vorschlag | Begründung |
|---|---|---|
| Backend | Python + FastAPI | reifes Ökosystem für Scraping/APIs, gut auf ARM, schnelle Entwicklung |
| Datenbank | SQLite (Datei im Volume) | einfach, kein extra Container, Backups trivial; Postgres bei Bedarf später |
| ORM/Migrationen | SQLAlchemy + Alembic | Standard, ausgereift |
| Frontend | TypeScript (z. B. SvelteKit oder React + Vite), i18n de/en | eine Codebasis für beide Sprachen, PWA-fähig |
| Auslieferung | ein Container: FastAPI liefert API + gebautes Frontend aus | minimaler Betrieb auf dem Pi |
| Preis-Abfragen | Adapter-Architektur, Hintergrundjobs, Cache/History | Plattformen unterscheiden sich stark, Scraper sind fragil |
| CI/CD | GitHub Actions: Lint/Test, Multi-Arch-Buildx, Push nach ghcr | automatische Images, Rollback über Tags/Digests |

Alternativen (z. B. Go als Backend für noch kleinere Images) werden in ADRs bewertet.

## 4. Grobe Architektur

- **Frontend (Browser/PWA):** Medienliste, Detailansicht, Suche/Filter, Preisvergleich, Einstellungen; UI-Sprache de/en.
- **Backend (FastAPI):** REST-API, Auth, Business-Logik, Scheduler für Preis-Checks.
- **Preis-Adapter:** je Plattform ein Modul (Suche nach ISBN/EAN/UPC/Titel, Preis-Snapshots); offizielle APIs bevorzugen, Rate-Limits und AGB beachten.
- **Datenhaltung:** SQLite + Cover-Bilder im Volume; Persistenz außerhalb des Containers (Bind-Mount/Volume).
- **Betrieb:** Docker-Container mit Healthcheck und Restart-Policy; Konfiguration über `.env`; optional Reverse Proxy für HTTPS.

### Repository-Struktur (grob)

```
backend/            # API, Business-Logik, Preis-Adapter
frontend/           # Web-UI (de/en)
docker/             # Dockerfile(s), Entrypoint
docs/adr/           # Architecture Decision Records (EN)
.github/workflows/  # CI, Multi-Arch-Build & Push nach ghcr
setup.sh            # Installer / Update / Rollback
PLAN.md
README.md           # DE
LICENSE
```

## 5. Grobes Datenmodell

- `Item`: Typ (Buch, DVD, Blu-ray, CD, Spiel, …), Titel, Autor/Interpret, Verlag, Jahr, ISBN/EAN/UPC, Auflage/Format, Zustand (z. B. neu/gebraucht), Status (Besitz, Wunsch, verkauft, verliehen), Kaufpreis/-datum, Standort/Regal, Notizen, Tags, Cover
- `PriceSnapshot`: Item, Plattform, Preis, Währung, Zustand, URL, Zeitstempel, Verfügbarkeit
- `Loan`: Item, Person, seit, zurück am
- `Setting` / `User`: Konfiguration, optionaler Admin-Login

## 6. Installer `setup.sh`

Einzelnes Bash-Skript im Repo-Root, idempotent, mit klaren Unterbefehlen:

- `install` – prüft OS/Architektur, installiert Docker falls nötig, legt `/opt/mybib` an (`data/`, `config/.env`), lädt Image, startet Container, wartet auf Healthcheck
- `update` – zieht neues Image (Tag/Digest), Healthcheck; bei Fehler automatischer Rollback auf die vorherige Version
- `rollback` – stellt vorherige Image-Version (und ggf. Konfigurationsstand) wieder her
- `status`, `logs` – Zustand und Logs
- `backup`, `restore` – Datenbank + Cover sichern/zurückspielen
- `uninstall [--purge]` – Container entfernen, Daten optional löschen
- Installierte Version und Rollback-Historie werden in einer Zustandsdatei (z. B. `/opt/mybib/state`) festgehalten; letzte N Versionen/Images bleiben verfügbar

## 7. Roadmap / Meilensteine

- **M0 – Repo-Grundlage (erledigt):** Git, Remote, `.gitignore`, EUPL-1.2, README, PLAN.md
- **M1 – Grundgerüst:** Backend-/Frontend-Skeleton, Dockerfile (multi-arch), lokale Entwicklung, CI mit Lint/Tests, erster Push nach ghcr
- **M2 – `setup.sh` MVP:** install/update/rollback/status/logs/uninstall inkl. Docker-Installation; Test auf x86_64 und Raspberry Pi
- **M3 – Medienverwaltung:** Schema + Migrationen, CRUD, Suche/Filter, UI de/en, Cover-Upload, Import (CSV, manuell)
- **M4 – Preisprüfung:** Adapter-Framework, erste Plattformen, manueller Preis-Check, Verlauf/Preisvergleich, geplante Checks, ToS-Hinweise
- **M5 – Pi-Härtung & Betrieb:** arm64/armv7-Images, Backup/Restore, Autostart, Doku (Installation, Update, Reverse Proxy/HTTPS)
- **M6 – Ausbau:** Barcode-Scan (Kamera/Handy), Verleih-Verwaltung, Wunschliste/Preisalarme, Statistiken, PWA, Export

## 8. Offene Entscheidungen

- Backend-Sprache final (Python vs. Go) → ADR
- Frontend-Framework → ADR
- Welche Preisplattformen zuerst? (z. B. eBay, Booklooker, rebuy, Momox, Medimops, ZVAB, Amazon, Discogs …) und welche davon per API
- Auth: LAN-only ohne Login vs. einfacher Admin-Login
- Ziel-Raspberry-Pi-Modell(e)/Architektur (arm64 vs. armv7)
- HTTPS/TLS: nur Reverse Proxy dokumentieren oder integrieren?

## 9. Geplante ADRs (englisch, `docs/adr/`)

- 0001 Backend language & framework
- 0002 Database
- 0003 Frontend stack & i18n
- 0004 Deployment, installer & rollback strategy
- 0005 Price-check adapter architecture & legal constraints
- 0006 Container image, registry & versioning
- 0007 Auth & security model
- 0008 Backup & restore

## 10. Nicht-Ziele (vorerst)

- Multi-Tenant/SaaS, native Mobile-Apps
- Automatischer Kauf/Verkauf
- Umgehung von Plattform-AGB oder Robots
