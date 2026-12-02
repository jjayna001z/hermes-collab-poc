"""The FastAPI app (F-04).

uvicorn calls create_app() itself (--factory), so importing this module never needs a database.
"""

from __future__ import annotations

from fastapi import FastAPI

from app.db import make_engine, make_session_factory
from app.routes import auth, me, tenants


def create_app(database_url: str | None = None) -> FastAPI:
    app = FastAPI(title="Hermes Collab API")
    app.state.session_factory = make_session_factory(make_engine(database_url))
    app.include_router(auth.router)
    app.include_router(me.router)
    app.include_router(tenants.router)

    @app.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
