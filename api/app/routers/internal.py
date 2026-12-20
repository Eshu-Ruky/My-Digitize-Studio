"""The worker service's routes, called by Cloud Tasks (JOB_RUNNER=cloud_tasks).

Mounted only when SERVICE_ROLE=worker. That Cloud Run service is not public:
Cloud Run checks the Cloud Tasks OIDC token before the request reaches here.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends

from ..config import get_settings
from ..services.digitizer import Workspace, run_digitize_job
from ..services.job_queue import fetch_inputs
from ..services.tool_jobs import run_resize_job
from ..store import Store, get_store

router = APIRouter()
log = logging.getLogger(__name__)


@router.post("/internal/jobs/{job_id}/run")
def run_job(job_id: str, store: Store = Depends(get_store)):
    """Runs the job inside this request, so Cloud Run keeps CPU for it. Always
    answers 200 once the job has an outcome, so Cloud Tasks retries only when
    the worker itself died mid-job."""
    job = store.get_job(job_id)
    if job is None:
        return {"job_id": job_id, "status": "missing"}
    if job["status"] in ("preview_ready", "failed"):
        return {"job_id": job_id, "status": job["status"]}  # a repeated task

    settings = get_settings()
    ws = Workspace.for_job(settings.jobs_root, job_id)
    try:
        fetch_inputs(job, ws, store)
    except Exception:
        log.exception("job %s: could not fetch its input files", job_id)
        ws.remove()
        store.update_job(job_id, {"status": "failed",
                                  "error_message": "We lost your upload. Please upload your artwork again."})
        return {"job_id": job_id, "status": "failed"}

    run_digitize_job(job_id, store=store, settings=settings)
    final = store.get_job(job_id) or {}
    return {"job_id": job_id, "status": final.get("status")}


@router.post("/internal/tools/resize/{file_id}/run")
def run_resize(file_id: str, store: Store = Depends(get_store)):
    """A stitch-file resize from the free tools page, run inside this request
    for the same reason. A repeated task finds the outcome and does nothing."""
    return {"id": file_id, "status": run_resize_job(file_id, store=store, settings=get_settings())}
