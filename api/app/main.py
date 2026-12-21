"""FastAPI app. Run: uvicorn app.main:app --reload (from api/)."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from .catalog import font_catalog, pricing_table
from .config import get_settings
from .routers import account, checkout, digitize, free, internal, jobs, measure, studio, tools
from .store import get_store

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.jobs_root.mkdir(parents=True, exist_ok=True)
    # BackgroundTasks die with the process: anything left mid-run is failed so
    # the customer sees "please upload again" instead of a spinner forever.
    # With Cloud Tasks, other instances may be mid-job and the queue retries a
    # job whose worker died, so nothing is reset at startup.
    if settings.job_runner == "cloud_tasks":
        yield
        return
    try:
        n = get_store().fail_stale_jobs()
        if n:
            log.warning("marked %d interrupted job(s) as failed", n)
    except Exception:
        log.exception("could not reset interrupted jobs")
    yield


app = FastAPI(title="Digitizing API", lifespan=lifespan)


@app.middleware("http")
async def plain_server_errors(request: Request, call_next):
    """Turn a crash into a plain JSON 500. This sits inside the CORS layer, so
    the browser can read the message instead of showing "Failed to fetch"."""
    try:
        return await call_next(request)
    except Exception:  # noqa: BLE001
        log.exception("unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={
            "detail": "Something went wrong on our side. Your design is saved; please try again."})


app.add_middleware(
    CORSMiddleware,
    allow_origins=[get_settings().web_base_url.rstrip("/"),
                   *[o.strip().rstrip("/") for o in get_settings().cors_extra_origins.split(",") if o.strip()]],
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "X-Session-Token", "X-Order-Token", "Content-Type"],
)

if get_settings().service_role == "worker":
    # Cloud Run worker service (not public): only the route Cloud Tasks calls.
    app.include_router(internal.router)
else:
    app.include_router(digitize.router, prefix="/api")
    app.include_router(jobs.router, prefix="/api")
    app.include_router(checkout.router, prefix="/api")
    app.include_router(account.router, prefix="/api")
    app.include_router(free.router, prefix="/api")
    app.include_router(measure.router, prefix="/api")
    app.include_router(tools.router, prefix="/api")
    app.include_router(studio.router, prefix="/api")


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/catalog")
def catalog():
    """Fonts and prices, for clients that don't bundle the shared JSON."""
    fc = font_catalog()
    return {
        "pricing": pricing_table(),
        "fonts": [{"id": f.id, "family": f.family, "puff_compatible": f.puff_compatible,
                   "puff_height_mm": fc.puff_height_range_mm(f) if f.puff_compatible else None}
                  for f in fc.fonts.values()],
    }
