"""Minimal FastAPI entrypoint for the W0 skeleton.

Business endpoints are declared so the contract paths exist; they answer 501
until later workitems implement them.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

app = FastAPI(title="AutoWonder Mission Control API", version="0.1.0")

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


def _not_implemented() -> JSONResponse:
    return JSONResponse(
        status_code=501,
        content={
            "error": "not_implemented",
            "detail": "Implemented after the W0 skeleton.",
        },
    )


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": app.version}


@app.get("/api/overview")
def overview() -> JSONResponse:
    return _not_implemented()


@app.get("/api/workitems/{id}")
def get_workitem(id: str) -> JSONResponse:
    return _not_implemented()


@app.get("/api/dispatches")
def list_dispatches() -> JSONResponse:
    return _not_implemented()


@app.get("/api/events/stream")
def stream_events() -> JSONResponse:
    return _not_implemented()
