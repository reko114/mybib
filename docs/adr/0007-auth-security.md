# ADR-0007: Auth & security model — solo admin, env password, passkeys, reverse-proxy TLS

- Status: Accepted
- Date: 2027-01-01

## Context

mybib is a self-hosted single-household app with exactly one administrator. The requirements are a simple admin login, the password configured in `.env`, and passkey support. TLS should not be implemented in the app; HTTPS is terminated by a reverse proxy and only documented.

## Decision

- **Single admin:** exactly one admin account; no registration, roles, or multi-user management.
- **Password:** `MYBIB_ADMIN_PASSWORD` is configured in `/opt/mybib/config/.env` (not committed, file mode `0600`, never logged). Changing the password means editing `.env` and restarting the container. The app refuses to start when this variable is missing.
- **Passkeys (WebAuthn):** after logging in with the password, the admin can register one or more passkeys. Passkey credentials (credential ID, public key, sign count, name, timestamps) are stored in SQLite. Passkeys are the preferred login method; the password remains as recovery/fallback.
- **Sessions:** server-side session token (opaque random token, stored hashed in SQLite) in an `HttpOnly`, `SameSite=Lax` cookie; `Secure` is set when served over HTTPS. Sessions expire after a configurable idle timeout. Login attempts are rate-limited. State-changing requests are protected against CSRF.
- **Public URL / WebAuthn:** `MYBIB_PUBLIC_URL` (external base URL, e.g. `https://bib.example.org`) configures WebAuthn relying-party ID/origin and correct links. Passkeys require a secure context (HTTPS or localhost).
- **HTTPS/TLS:** TLS is not terminated by the app or container. Operators run a reverse proxy (e.g. Caddy, nginx, Traefik) in front of the container; setup and examples are documented in `docs/reverse-proxy.md`. The app derives WebAuthn origin/RP ID and cookie security from `MYBIB_PUBLIC_URL` and does not implicitly trust forwarded headers.

## Consequences

- No password-hash storage or password-reset flow is needed; `.env` is the single source of truth for the password.
- Passkey login depends on a correctly configured external HTTPS URL and reverse proxy.
- Documentation must include reverse-proxy examples and notes on secure cookie and proxy-header settings.
- No multi-user or sharing features without a future ADR.
