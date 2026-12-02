"""FastAPI entrypoint for the AutoWonder Mission Control API.

Exposes the contract REST surface under ``/api`` and, when a production
frontend build is present, serves ``frontend/dist`` as a single-page app.
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.routers import api_router

API_VERSION = "0.1.0"
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"

app = FastAPI(title="AutoWonder Mission Control API", version=API_VERSION)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ],
    allow_credentials=False,
    allow_methods=["GET", "HEAD", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api")


class SPAStaticFiles(StaticFiles):
    """Serve the Vite build and fall back to ``index.html`` for client routes."""

    async def get_response(self, path: str, scope):
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code != 404:
                raise
            return await super().get_response("index.html", scope)


def _frontend_dist() -> Path | None:
    if FRONTEND_DIST.is_dir() and (FRONTEND_DIST / "index.html").is_file():
        return FRONTEND_DIST
    return None


_dist = _frontend_dist()
if _dist is not None:
    app.mount("/", SPAStaticFiles(directory=_dist, html=True), name="frontend")
