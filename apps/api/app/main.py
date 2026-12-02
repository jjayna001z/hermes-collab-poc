"""The FastAPI app (F-04, F-05).

uvicorn calls create_app() itself (--factory), so importing this module never needs a database.
"""

from __future__ import annotations

import httpx2
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.db import make_engine, make_session_factory
from app.hermes import HermesUnavailable
from app.routes import auth, me, tenants


def create_app(
    database_url: str | None = None,
    *,
    encryption_key: str | None = None,
    hermes_transport: httpx2.BaseTransport | None = None,
) -> FastAPI:
    """Build the app. Tests pass their own database, encryption key and a fake Hermes."""
    app = FastAPI(title="Hermes Collab API")
    app.state.session_factory = make_session_factory(make_engine(database_url))
    app.state.encryption_key = encryption_key  # None: read APP_ENCRYPTION_KEY when first needed
    app.state.hermes_transport = hermes_transport  # None: real network calls
    app.include_router(auth.router)
    app.include_router(me.router)
    app.include_router(tenants.router)

    @app.exception_handler(HermesUnavailable)
    def hermes_unavailable(request: Request, exc: HermesUnavailable) -> JSONResponse:
        # never pass Hermes's own error on: it may name internal URLs
        return JSONResponse(status_code=502, content={"detail": "Agent is not reachable"})

    @app.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
