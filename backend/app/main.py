"""FastAPI application factory.

Serves all `/api/*` routes AND, when `frontend/dist` is built, serves the
production React SPA on the same origin so the whole app hosts from one port.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, Callable

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .routes import create_admin_router

FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


def create_app(
    db: Any,
    skip_auth: bool = False,
    get_today: Callable[[], date] = date.today,
    serve_frontend: bool = True,
) -> FastAPI:
    app = FastAPI(
        title="SmartAttend — Attendance, Approval & Reports API",
        version="1.0.0",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.cors_origin, "http://localhost:5000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition"],
    )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException):
        return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})

    @app.get("/api/health")
    def health():
        return {"status": "ok", "service": "smartattend-python-fastapi"}

    app.include_router(create_admin_router(db, skip_auth=skip_auth, get_today=get_today))

    # Serve built React frontend on the same origin (single-URL hosting)
    if serve_frontend and FRONTEND_DIST.is_dir():
        assets_dir = FRONTEND_DIST / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        index_file = FRONTEND_DIST / "index.html"

        @app.get("/{full_path:path}")
        def serve_spa(full_path: str):
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail=f"Route not found: /{full_path}")
            candidate = (FRONTEND_DIST / full_path).resolve()
            if (
                full_path
                and candidate.is_file()
                and candidate.is_relative_to(FRONTEND_DIST.resolve())
            ):
                return FileResponse(str(candidate))
            return FileResponse(str(index_file))

    return app
