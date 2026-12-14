"""FastAPI app. Run: uvicorn app.main:app --reload (from api/)."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .catalog import font_catalog, pricing_table
from .config import get_settings
from .routers import checkout, digitize, jobs
from .store import get_store

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.jobs_root.mkdir(parents=True, exist_ok=True)
    # BackgroundTasks die with the process: anything left mid-run is failed so
    # the customer sees "please upload again" instead of a spinner forever.
    # (With several API replicas, move this to a worker that owns the jobs.)
    try:
        n = get_store().fail_stale_jobs()
        if n:
            log.warning("marked %d interrupted job(s) as failed", n)
    except Exception:
        log.exception("could not reset interrupted jobs")
    yield


app = FastAPI(title="Digitizing API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[get_settings().web_base_url],
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "X-Session-Token", "X-Order-Token", "Content-Type"],
)

app.include_router(digitize.router, prefix="/api")
app.include_router(jobs.router, prefix="/api")
app.include_router(checkout.router, prefix="/api")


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
