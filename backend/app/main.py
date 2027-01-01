from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from .config import Settings
from .database import make_engine, make_sessionmaker
from .migrations import run_migrations
from .prices import schedule_prices
from .routers import app_settings, auth, items, metadata

APP_VERSION = "0.1.0"
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


class CsrfHeaderMiddleware(BaseHTTPMiddleware):
    """Require the custom header on state-changing API requests (CSRF defence)."""

    async def dispatch(self, request: Request, call_next):
        if (
            request.method in UNSAFE_METHODS
            and request.url.path.startswith("/api/")
            and request.headers.get("x-requested-with") != "mybib"
        ):
            return JSONResponse(
                {"detail": "Missing or invalid X-Requested-With header"},
                status_code=403,
            )
        return await call_next(request)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        run_migrations(settings)
        engine = make_engine(settings)
        app.state.engine = engine
        app.state.SessionLocal = make_sessionmaker(engine)
        app.state.http_client_factory = lambda timeout: httpx.AsyncClient(timeout=timeout)
        app.state.price_lock = asyncio.Lock()
        worker = asyncio.create_task(schedule_prices(app.state))
        try:
            yield
        finally:
            worker.cancel()
            with suppress(asyncio.CancelledError):
                await worker
            engine.dispose()

    app = FastAPI(title="mybib", version=APP_VERSION, lifespan=lifespan)
    app.state.settings = settings
    app.add_middleware(CsrfHeaderMiddleware)

    @app.get("/api/health", tags=["meta"])
    def health() -> dict[str, str]:
        return {"status": "ok", "version": APP_VERSION}

    app.include_router(auth.router, prefix="/api")
    app.include_router(items.router, prefix="/api")
    app.include_router(app_settings.router, prefix="/api")
    app.include_router(metadata.router, prefix="/api")

    static_dir = settings.static_dir.resolve()
    index_file = static_dir / "index.html"

    if static_dir.is_dir() and (static_dir / "_app").is_dir():
        app.mount("/_app", StaticFiles(directory=static_dir / "_app"), name="app-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str):
        if full_path.startswith("api/") or full_path == "api":
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        if not index_file.is_file():
            return JSONResponse(
                {"detail": "Frontend not built. Run 'npm run build' in frontend/."},
                status_code=404,
            )
        if full_path:
            candidate = (static_dir / full_path).resolve()
            if candidate.is_file() and static_dir in candidate.parents:
                return FileResponse(candidate)
        return FileResponse(index_file)

    return app


app = create_app()
