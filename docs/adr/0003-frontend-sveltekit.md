# ADR-0003: Frontend stack and i18n — TypeScript + SvelteKit (static SPA)

- Status: Accepted
- Date: 2027-01-01

## Context

The UI must support German and English, run as a PWA-capable web app in the browser, and be served from the same container as the FastAPI backend. Raspberry Pi deployment favors small bundle sizes and low runtime overhead. A self-hosted single-admin app does not need SSR or SEO.

Alternatives considered:

- **React + Vite:** large ecosystem, but more boilerplate and a larger baseline bundle.
- **Vue + Vite:** viable, but Svelte offers comparable capability with less code.
- **Server-rendered meta-framework:** unnecessary complexity; no SEO requirement and auth is single-admin.

## Decision

Use **TypeScript with SvelteKit** and `adapter-static` in SPA mode. The build output consists of static assets served by FastAPI; routing is client-side.

- UI strings live in German and English message catalogs; both languages are required for every feature.
- Use an i18n integration with `de` and `en` message catalogs (e.g. Paraglide or svelte-i18n); German is the default, with browser-language detection.
- The app is installable as a PWA and calls the REST API on the same origin.

### Frontend design

- **Routes:** `/login`, inventory list (search/filter), item detail (price comparison + history), settings (language, price platforms, passkeys). SPA fallback is handled by the backend for client-side routes.
- **Visual style:** mobile-first, responsive layout, light and dark theme via CSS custom properties; no heavy UI component framework, only small Svelte components and plain CSS.
- **State & data:** Svelte 5 runes/stores; a small typed `fetch` API client against `/api`; no global state library.
- **Auth UI:** login page offers password login and a "Sign in with passkey" button (WebAuthn via `@simplewebauthn/browser`); session cookie handled by the backend.
- **i18n:** all visible strings go through the translation catalogs; no hardcoded text in components.
- **No external runtime resources:** system font stack only, no Google Fonts/CDN/remote scripts/icons/analytics. All CSS, JS, SVG icons and the web app manifest are bundled locally and served by mybib itself. CI fails if built HTML/CSS references external URLs.

## Consequences

- No Node.js runtime in production; only the static build is shipped in the Python container.
- SvelteKit features that require a server are not available (no SSR, no server load functions).
- i18n keys must be maintained in both `de` and `en`; missing translations are treated as bugs.
