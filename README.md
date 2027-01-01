# mybib

Selbst gehostete Web-Anwendung zur Verwaltung von Büchern, DVDs, Blu-rays, CDs, Spielen und ähnlichen Medien mit Preisverlauf für Ankaufspreise. Läuft im Docker-Container und später auch auf einem Raspberry Pi.

- Projektplan & Roadmap: [PLAN.md](PLAN.md)
- Architekturentscheidungen (ADRs): [docs/adr/](docs/adr/)
- Reverse Proxy / HTTPS: [docs/reverse-proxy.md](docs/reverse-proxy.md)
- Status: **erster lauffähiger Entwurf** (M1 umgesetzt, M3/M4 teilweise)

> **Hinweis: Nur zu Testzwecken, Nutzung auf eigene Verantwortung.**
> mybib steht in keiner Verbindung zu momox oder rebuy und ist von ihnen nicht freigegeben. Die Preisabfrage bei momox nutzt eine undokumentierte Schnittstelle der momox-Webseite. Ob die Anbieter automatisierte Abfragen erlauben, ist nicht geklärt. Prüfe vor der Nutzung selbst deren Nutzungsbedingungen. Preise können falsch oder veraltet sein, verbindlich ist nur das Angebot beim Anbieter. Unter **Einstellungen → Preisplattformen** lässt sich jede Abfrage abschalten.

## Funktionen im Entwurf

- **Mediathek:** Listenansicht mit Cover-Thumbnails, Anlegen, Bearbeiten, Löschen, Suche, Filter nach Status und Medienart; Medienarten **Manga** und **Karte** (Land-/Wanderkarte), Status **Zu verkaufen** und **Entsorgt**; Standardfilter blendet verkaufte und entsorgte Medien aus (per Checkbox oder Statusfilter einblendbar); „Zur Mediathek wechseln“-Link im Hinzufügen-/Import-Bereich
- **Zusatzfelder:** Herkunft und Eigentümer:in als Freitext mit Vorschlägen aus bestehenden Werten (z. B. Rebuy, Carina); bei Status „Verkauft“ erscheinen Verkaufspreis, Verkaufsdatum, Käufer:in und Rechnungsnummer
- **Covers & CSV-Import:** Cover-Upload/Ersetzen/Entfernen auf der Detailseite (JPEG/PNG/WebP/GIF, max. 5 MB, lokal unter `data/covers/`); CSV-Import mit deutschem/englischem Spalten- und Wertemapping (`;` oder `,`) inkl. der neuen Felder, Fehlerliste je Zeile und Vorlagen-Download
- **Barrierefreie/gendernde Sprache:** deutsche Oberfläche nutzt Autor:in, Eigentümer:in, Käufer:in u. a.
- **Schnell erfassen:** Nach dem Scan, mit Enter oder beim Verlassen des geänderten ISBN/EAN/UPC-Felds sucht mybib nach Metadaten. Die Suche ergänzt leere Felder und behält eigene Angaben bei. Beim Öffnen eines vorhandenen Mediums wird keine Suche ausgelöst.
- **Ankaufspreise:** Automatische Abfrage für momox.at über die ISBN/EAN/UPC und für rebuy.de über einen einmal hinterlegten Produktlink, manuelle Eingabe, Preisverlauf
- **Auth:** Solo-Admin-Login mit Passwort aus `.env`, WebAuthn-Passkeys (registrieren unter Einstellungen, Login mit Passkey)
- **UI:** Deutsch/Englisch, helles/dunkles Farbschema, mobile-first; **keine externen Laufzeit-Ressourcen** (System-Fonts, keine CDNs/Fonts aus dem Internet); „Medium hinzufügen“ blendet die bestehende Liste aus
- **Betrieb:** Docker-Image (amd64 + arm64), `setup.sh` (install/update/rollback/status/logs/backup/restore/uninstall)

## Ankaufspreise prüfen

1. Setze den Status auf **Zu verkaufen** und trage eine ISBN, EAN oder UPC ein.
2. Für momox genügt die Nummer. Für rebuy klicke im Formular auf **Bei rebuy suchen**, kopiere die Adresse der Produktseite und füge sie als **rebuy-Link** ein. Das ist pro Medium einmal nötig, weil rebuy die automatische Suche in `robots.txt` untersagt. Beim CSV-Import geht das über die Spalte `rebuy_link`.
3. Unter **Einstellungen → Preisplattformen** wählst du die Anbieter und das Intervall (1–30 Tage, Standard 3). Beide sind anfangs aktiv. Ohne ausgewählte Plattform gibt es keine automatischen Abfragen. Beachte die Nutzungsbedingungen der Anbieter.
4. Bei laufendem Server beginnt etwa alle 5 Minuten (zufällig 4–6) eine Prüfung für ein Medium mit passendem Status und Kennung. Der erste Durchlauf für 50 Medien dauert gut 4 Stunden. Ab 50 automatisch geprüften Medien warnt mybib in der Mediathek und den Einstellungen, weil viele Anfragen das Risiko einer Sperre erhöhen. Das Intervall gilt pro Medium ab dem letzten Versuch. Pausen und Prüfzeitpunkte bleiben über Neustarts erhalten. Betreibe nur einen Uvicorn-Prozess.
5. mybib übernimmt einen Preis nur, wenn die EAN beim Anbieter zum Medium passt. Kauft er es nicht an, erscheint **Wird derzeit nicht angekauft**; der letzte gespeicherte Preis bleibt erhalten. Sperrt ein Anbieter den Zugriff, pausiert mybib ihn mindestens 24 Stunden.
6. Funktioniert die automatische Abfrage bei **momox.at** nicht, kannst du Preise halbautomatisch übernehmen. Unter **momox-Preise** stehen Medien, die im Intervall noch nicht abgefragt wurden. Ziehe dort einmal das Lesezeichen **An mybib senden** in deine Lesezeichenleiste. Danach öffnest du jeweils ein Angebot, klickst das Lesezeichen an und bestätigst den Preis in mybib. Wird ein Medium nicht angekauft, blendet **Nicht angekauft** es bis zum nächsten Intervall aus.
7. Auf der Detailseite kannst du über **Ankaufspreis manuell eintragen** den Anbieter öffnen und ein abgelesenes Angebot in Euro erfassen. Dieser Eintrag ist als manuell gekennzeichnet und ändert den Prüfzeitplan nicht. Alte Einträge aus der früheren Shop-Suche bleiben als unbestätigter Altbestand im Verlauf und werden aus der Übersicht der letzten Ankaufspreise ausgeblendet.

## Lokale Entwicklung

Voraussetzungen: Python ≥ 3.12, Node.js ≥ 22 (für den Entwurf mit SvelteKit 3/TypeScript 7 getestet mit Node 26), npm.

### Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Konfiguration als Umgebungsvariablen (oder `.env` anlegen, siehe `.env.example`):

```bash
export MYBIB_ADMIN_PASSWORD=mein-passwort
export MYBIB_PUBLIC_URL=http://localhost:8000
export MYBIB_DATA_DIR=../data
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Tests und Lint:

```bash
cd backend
pytest -q
ruff check app tests
```

### Frontend

```bash
cd frontend
npm install
npm run dev     # Entwicklungsserver auf http://localhost:5173 (proxyt /api nach :8000)
npm run check   # svelte-check / TypeScript
npm run build   # erzeugt frontend/build, wird von FastAPI ausgeliefert
```

Nach `npm run build` liefert das Backend die App direkt unter `http://localhost:8000` aus.

## Docker & Betrieb (Entwurf)

```bash
docker build -f docker/Dockerfile -t ghcr.io/reko114/mybib:local .
docker run -d --name mybib \
  --env-file .env \
  -v mybib-data:/data \
  -p 8080:8000 \
  ghcr.io/reko114/mybib:local
```

Oder über den Installer (auf dem Zielsystem, als root):

```bash
sudo ./setup.sh install            # installiert Docker falls nötig, legt /opt/mybib an
sudo ./setup.sh update 0.1.0       # neues Image, automatischer Rollback bei Healthcheck-Fehler
sudo ./setup.sh rollback
sudo ./setup.sh status
sudo ./setup.sh logs
sudo ./setup.sh backup
sudo ./setup.sh restore [archiv]
sudo ./setup.sh uninstall [--purge]
```

Installierte Dateien liegen unter `/opt/mybib` (`data/`, `config/.env`, `backups/`, `state`, `history`). Beim ersten `install` wird ein Admin-Passwort generiert und in `/opt/mybib/config/.env` (`MYBIB_ADMIN_PASSWORD`) geschrieben. `MYBIB_PUBLIC_URL` auf die externe URL setzen (z. B. `https://bib.example.org`), sonst funktionieren Passkeys nicht korrekt.

## Konfiguration

| Variable | Beschreibung | Standard |
|---|---|---|
| `MYBIB_ADMIN_PASSWORD` | Admin-Passwort (Pflicht; in `.env`, nie committen) | – |
| `MYBIB_PUBLIC_URL` | Externe Basis-URL (WebAuthn-Origin/RP-ID, sichere Cookies bei https) | `http://localhost:8000` |
| `MYBIB_HOST_PORT` | Host-Port für `setup.sh` | `8080` |
| `MYBIB_DATA_DIR` | Datenverzeichnis (SQLite + Dateien) | `./data` bzw. `/data` im Container |
| `MYBIB_STATIC_DIR` | Verzeichnis des gebauten Frontends | `frontend/build` bzw. `/app/static` im Container |

Siehe [.env.example](.env.example). `.env` ist in `.gitignore`; nur `.env.example` wird committet.

## HTTPS/TLS

TLS wird nicht im Container beendet. Es wird ausschließlich der Betrieb hinter einem Reverse Proxy (Caddy, nginx, Traefik) dokumentiert: [docs/reverse-proxy.md](docs/reverse-proxy.md).

## Bekannte Grenzen des Entwurfs

- Die momox-Schnittstelle ist undokumentiert und kann jederzeit wegfallen oder sich ändern. Bei rebuy.de sind nur Medien unterstützt, keine Elektronik. Ändert rebuy den Seitenaufbau, muss der Adapter angepasst werden.
- Kamera-Scan benötigt HTTPS (oder localhost) und Kameraberechtigung. Für ISBN-10/13 werden Open Library, DNB, Google Books und MusicBrainz der Reihe nach abgefragt. Sonstige EAN-8/13 und UPC-A gehen nur an MusicBrainz; gescannte UPC-E werden in UPC-A umgewandelt. Für DVDs und Spiele ist die Abdeckung gering. Keine Titelsuche.
- Keine Verleihverwaltung.
- `Dockerfile` und `setup.sh` (install/update/rollback/status/backup/restore/uninstall) wurden auf arm64 mit echtem Docker getestet; Test auf einem Raspberry Pi und echte multi-arch-Push-Läufe stehen noch aus.
- Kein armv7-Image im ersten Entwurf.

## Lizenz

Dieses Projekt steht unter der **European Union Public Licence v. 1.2 (EUPL-1.2)**.
Der vollständige Lizenztext befindet sich in [LICENSE](LICENSE).
