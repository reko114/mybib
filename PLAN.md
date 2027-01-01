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
- **Laufzeit-Ressourcen:** keine unnötigen externen Ressourcen nachladen (keine Web-Fonts, CDNs, Analytics); System-Font-Stack und lokal gebündelte Assets
- **Auth:** Single-Admin-Login (genau ein Admin), Passwort aus `.env`, zusätzlich Passkeys (WebAuthn)
- **HTTPS/TLS:** TLS-Terminierung ausschließlich über Reverse Proxy; wird dokumentiert, nicht im Container implementiert
- **Repo:** öffentlich, Entwicklung auf `main`, Releases über Version-Tags (SemVer)

## 3. Technik-Stack (Entscheidungen per ADR)

| Bereich | Entscheidung/Vorschlag | Status & Begründung |
|---|---|---|
| Backend | Python + FastAPI | **festgelegt** (ADR-0001): reifes Ökosystem für Scraping/APIs, gut auf ARM, schnelle Entwicklung |
| Frontend | TypeScript + SvelteKit (statische SPA), i18n de/en | **festgelegt** (ADR-0003): kleine Bundles, wenig Boilerplate, PWA-fähig |
| Preisplattformen | rebuy.de und momox.at (zunächst), je Plattform ein Adapter | **festgelegt** (ADR-0005): Adapter-Architektur, offizielle APIs bevorzugen, sonst Scraping im Rahmen von AGB/robots.txt |
| Auth | Single-Admin: Passwort aus `.env` + Passkeys (WebAuthn) | **festgelegt** (ADR-0007): kein Multi-User, einfacher Betrieb |
| HTTPS/TLS | nur über dokumentierten Reverse Proxy | **festgelegt** (ADR-0007): kein TLS im Container |
| Datenbank | SQLite (Datei im Volume) | **festgelegt** (ADR-0002): einfach, kein extra Container, Backups trivial |
| ORM/Migrationen | SQLAlchemy + Alembic | **festgelegt** (ADR-0002): Standard, Migrationen beim Start |
| Auslieferung | ein Container: FastAPI liefert API + gebautes Frontend aus | **festgelegt** (ADR-0004/0006): minimaler Betrieb auf dem Pi |
| Preis-Abfragen | manueller Check, Hintergrundprüfung, manuelle Erfassung und Verlauf | **umgesetzt** (ADR-0005, ADR-0012, ADR-0014, ADR-0015): rebuy automatisch über Produktlink, momox über EAN (undokumentierte Schnittstelle, nur zu Testzwecken) |
| CI/CD | GitHub Actions: Lint/Test, Multi-Arch-Buildx, Push nach ghcr | **festgelegt** (ADR-0004/0006): automatische Images, Rollback über Tags/Digests |

Getroffene Entscheidungen stehen in `docs/adr/`; offene Punkte siehe Abschnitt 8.

## 4. Grobe Architektur

- **Frontend (Browser/PWA):** Medienliste, Detailansicht, Suche/Filter, Preisvergleich, Einstellungen; UI-Sprache de/en.
- **Backend (FastAPI):** REST-API, Auth (Single-Admin, Passwort + Passkeys), Business-Logik, Scheduler für Preis-Checks.
- **Preis-Adapter:** je Plattform ein Modul (zunächst rebuy.de, momox.at; Suche nach ISBN/EAN/UPC/Titel, Preis-Snapshots); offizielle APIs bevorzugen, Rate-Limits, AGB und robots.txt beachten.
- **Datenhaltung:** SQLite + Cover-Bilder im Volume; Persistenz außerhalb des Containers (Bind-Mount/Volume).
- **Betrieb:** Docker-Container mit Healthcheck und Restart-Policy; Konfiguration über `.env`; HTTPS/TLS ausschließlich über dokumentierten Reverse Proxy (z. B. Caddy, nginx, Traefik; siehe `docs/reverse-proxy.md`), nicht im Container; keine externen Laufzeit-Ressourcen (Fonts/CDNs) im Frontend.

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

- `Item`: Typ (Buch, DVD, Blu-ray, CD, Spiel, Manga, Karte, …), Titel, Autor:in/Interpret:in, Verlag, Jahr, ISBN/EAN/UPC, Auflage/Format, Zustand (z. B. neu/gebraucht), Status (Besitz, Wunsch, zu verkaufen, verkauft, verliehen, entsorgt), Herkunft (Freitext mit Vorschlägen), Eigentümer:in (Freitext mit Vorschlägen), Kaufpreis/-datum, Verkaufspreis/-datum/Käufer:in/Rechnungsnummer (bei verkauft), Standort/Regal, Notizen, Tags, Cover
- `PriceSnapshot`: Item, Plattform, Preis, Währung, Zustand, URL, Zeitstempel, Verfügbarkeit
- `Loan`: Item, Person, seit, zurück am
- `Setting`: Konfiguration
- `Passkey` (WebAuthn-Credential): Admin-Passkeys (Credential-ID, Public Key, Sign-Count, Name, Zeitstempel); Admin ist solo, Passwort liegt in `.env` (kein User-Management)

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

- **M0 – Repo-Grundlage (erledigt):** Git, Remote, `.gitignore`, EUPL-1.2, README, PLAN.md, ADRs 0001–0008
- **M1 – Grundgerüst (erledigt, Entwurf):** Backend (FastAPI, SQLAlchemy/Alembic, SQLite), Frontend (SvelteKit SPA, de/en), Auth + Passkeys, Dockerfile (multi-arch), lokale Entwicklung, CI mit Lint/Tests, Push nach ghcr
- **M2 – `setup.sh` MVP (auf arm64 mit Docker getestet):** install/update/rollback/status/logs/backup/restore/uninstall inkl. Docker-Installation; Test auf Raspberry Pi und echtem x86_64 noch offen
- **M3 – Medienverwaltung (teilweise):** Schema + Migrationen, CRUD, Suche/Filter (Standardfilter blendet Verkauftes/Entsorgtes aus), Listenansicht mit Cover-Thumbnails, UI de/en (gendern), Medienarten Manga/Karte, Status „zu verkaufen“/„entsorgt“, Herkunft/Eigentümer:in mit Vorschlägen, Verkaufsfelder, Barcode-Scan und automatische Metadatensuche (ISBN/EAN/UPC; Open Library, DNB, Google Books, MusicBrainz; ADR-0009, ADR-0013), Cover-Upload und CSV-Import (ADR-0010, ADR-0011) erledigt
- **M4 – Preisprüfung (teilweise):** Manuelle Einträge, Preisverlauf, Einzelprüfung, Hintergrundprüfung für „Zu verkaufen“ mit Kennung, Plattformpausen und Nutzungshinweise umgesetzt. Intervall 1–30 Tage (Standard 3), maximal ein Medium etwa alle 5 Minuten (±1 Minute Zufall), Warnung ab 50 Medien. rebuy.de live getestet, momox.at über undokumentierte Schnittstelle (ADR-0015).
- **M5 – Pi-Härtung & Betrieb (teilweise):** Backup/Restore-Skripte, Reverse-Proxy-/HTTPS-Doku und GitHub-Actions-Build (amd64/arm64) vorbereitet; armv7-Images, Autostart und Test auf Raspberry Pi offen
- **M6 – Ausbau:** Barcode-Scan (Kamera/Handy), Verleih-Verwaltung, Wunschliste/Preisalarme, Statistiken, PWA/Offline, Export

## 8. Offene Entscheidungen

- Ziel-Raspberry-Pi-Modell(e)/Architektur (arm64 vs. armv7)
- Freigabe durch momox: Die genutzte Schnittstelle ist undokumentiert, die Nutzungsbedingungen sind ungeklärt (ADR-0015).

Bereits entschieden (siehe ADRs): Backend Python + FastAPI, Frontend TypeScript + SvelteKit, SQLite + SQLAlchemy/Alembic, Preisplattformen rebuy.de und momox.at, Single-Admin-Auth mit Passwort aus `.env` und Passkeys, HTTPS/TLS nur per Reverse Proxy, Container-Registry/Versionierung, Backup/Restore, keine externen Laufzeit-Ressourcen (Fonts/CDNs).

## 9. ADRs (englisch, `docs/adr/`)

- 0001 Backend language & framework – erledigt
- 0002 Database – erledigt
- 0003 Frontend stack & i18n – erledigt
- 0004 Deployment, installer & rollback strategy – erledigt
- 0005 Price-check adapter architecture & legal constraints – erledigt
- 0006 Container image, registry & versioning – erledigt
- 0007 Auth & security model – erledigt
- 0008 Backup & restore – erledigt
- 0009 ISBN camera scanning & metadata lookup – erledigt
- 0010 Cover images & CSV import – erledigt
- 0011 Origin, owner, sale fields, manga/disposed & archive filter – erledigt
- 0012 Scheduled buyback checks – umgesetzt, Anbieterzugang eingeschränkt
- 0013 Automatic identifier lookup and form ownership – erledigt
- 0014 Linked rebuy pages instead of searches – umgesetzt
- 0015 momox offer API – umgesetzt, ohne Freigabe durch momox

## 10. Nicht-Ziele (vorerst)

- Multi-Tenant/SaaS, native Mobile-Apps
- Automatischer Kauf/Verkauf
- Umgehung von Bot-Prüfungen oder Zugriffssperren (Ausnahme zu `robots.txt` bei momox: ADR-0015)
