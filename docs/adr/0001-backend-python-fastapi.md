# ADR-0001: Backend language and framework — Python + FastAPI

- Status: Accepted
- Date: 2027-01-01

## Context

mybib needs a self-hosted backend that runs on x86_64 and Raspberry Pi (arm64 primary) inside a single Docker image. It must expose a REST API, serve the static frontend, handle authentication (password + passkeys), and integrate price-check adapters for rebuy.de and momox.at that may require HTML parsing and scheduled background jobs.

Alternatives considered:

- **Go:** smaller images and lower memory footprint, but weaker ecosystem for HTML scraping helpers and lower development velocity for this project.
- **Node.js/TypeScript:** shares language with the frontend, but less mature for the planned data/scraping stack on ARM.

## Decision

Use **Python with FastAPI** as the backend language and web framework, served by Uvicorn (ASGI).

- FastAPI provides typed request/response handling via Pydantic, dependency injection, OpenAPI docs, and async support.
- Python's ecosystem covers HTTP clients, HTML parsing, scheduling, and WebAuthn libraries.
- Python runs well on Debian-based arm64 images.

## Consequences

- Backend dependencies are managed in Python (exact tooling decided with the M1 skeleton).
- Keep the image lean for the Raspberry Pi; avoid heavy native dependencies where possible.
- The frontend is served as static files by FastAPI (see ADR-0003).
- Database/ORM choices are tracked separately in ADR-0002.
