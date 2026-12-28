"""The worker service's routes, called by Cloud Tasks (JOB_RUNNER=cloud_tasks).

Mounted only when SERVICE_ROLE=worker. That Cloud Run service is not public:
Cloud Run checks the Cloud Tasks OIDC token before the request reaches here.
"""
from __future__ import annotations

import logging
import subprocess
import tempfile
import time
from pathlib import Path

from fastapi import APIRouter, Depends

from ..config import get_settings
from ..services.digitizer import Workspace, blank_canvas_svg, run_digitize_job
from ..services.job_queue import fetch_inputs
from ..services.studio_job import run_studio_job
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


# A 10 mm line: enough for the engine to plan and write a stitch file.
_WARM_SVG = blank_canvas_svg(10, 10).replace(
    "></svg>", '><path id="warm" d="M 5 5 L 30 30" style="fill:none;stroke:#000000;stroke-width:1"/></svg>')
WARM_TIMEOUT_SECONDS = 20


@router.post("/internal/warm")
def warm():
    """Called (job_queue.wake_worker) when a customer starts an order. Getting here
    started the instance; one tiny engine run then loads the CLI and the engine
    from disk, so the customer's job doesn't pay for that either. Short on purpose:
    the worker takes one request at a time, and a job arriving meanwhile is sent to
    another instance. Always 200, so Cloud Tasks never retries a wake-up."""
    settings = get_settings()
    started = time.monotonic()
    ok = False
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        (work / "warm.svg").write_text(_WARM_SVG)
        project = str(work / "warm.inkstitch-cli.json")
        try:
            for args in (["document", "open", "--project", project, "--svg", str(work / "warm.svg")],
                         ["export", "file", "--project", project, "--format", "dst",
                          "--out", str(work / "warm.dst")]):
                left = WARM_TIMEOUT_SECONDS - (time.monotonic() - started)
                if left <= 1:
                    break
                subprocess.run([settings.cli_bin, "--json", *args], cwd=work, capture_output=True,
                               timeout=left, check=True)
            else:
                ok = True
        except (OSError, subprocess.SubprocessError) as exc:
            log.info("warm-up engine run skipped: %s", type(exc).__name__)
    return {"warm": True, "engine": ok, "seconds": round(time.monotonic() - started, 1)}


@router.post("/internal/tools/resize/{file_id}/run")
def run_resize(file_id: str, store: Store = Depends(get_store)):
    """A stitch-file resize from the free tools page, run inside this request
    for the same reason. A repeated task finds the outcome and does nothing."""
    return {"id": file_id, "status": run_resize_job(file_id, store=store, settings=get_settings())}


@router.post("/internal/studio/{job_id}/run")
def run_studio(job_id: str, store: Store = Depends(get_store)):
    """A design saved from the Design Studio, sewn by the engine inside this request."""
    return {"job_id": job_id, "status": run_studio_job(job_id, store=store, settings=get_settings())}
