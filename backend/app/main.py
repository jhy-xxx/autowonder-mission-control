"""FastAPI entrypoint for the AutoWonder Mission Control API.

Exposes the contract REST surface under ``/api`` and, when a production
frontend build is present, serves ``frontend/dist`` as a single-page app.
"""

from pathlib import Path
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.aw_client import AwClient
from app.config import Settings
from app.routers import api_router
from app.routers import state as state_module

API_VERSION = "0.1.0"
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    repo = state_module.InMemoryRepository()
    state_module.set_repository(repo)
    try:
        settings = Settings.from_env()
    except Exception as exc:
        logger.warning("platform polling disabled: %s", exc)
        yield
        return

    client = AwClient(
        settings.base_url,
        settings.username,
        settings.password,
        workspace_id=settings.workspace_id,
        timeout=settings.request_timeout,
    )
    await client.__aenter__()

    async def refresh_loop() -> None:
        while True:
            try:
                await client.login()
                if settings.workspace_id:
                    await client.switch_workspace(settings.workspace_id)
                executors = await client.list_executors()
                agents = await client.list_agents()
                workitems = await client.list_workitems()
                dispatches = await client.list_dispatches()
                repo.replace_all(
                    executors=[item.as_dict() for item in executors],
                    agents=[item.as_dict() for item in agents],
                    workitems=[item.as_dict() for item in workitems],
                    dispatches=[item.as_dict() for item in dispatches],
                )
            except Exception as exc:
                logger.warning("platform refresh failed: %s", exc)
            await asyncio.sleep(settings.resource_interval)

    task = asyncio.create_task(refresh_loop())
    try:
        yield
    finally:
        task.cancel()
        await client.aclose()


app = FastAPI(title="AutoWonder Mission Control API", version=API_VERSION, lifespan=lifespan)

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
