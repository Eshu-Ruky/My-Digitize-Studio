"""Start a digitize job, in this process or through Google Cloud Tasks.

JOB_RUNNER=background (one server, e.g. local or Render): the job runs in
this process after the upload has answered, as before.

JOB_RUNNER=cloud_tasks (Google Cloud Run): Cloud Run stops giving a container
CPU once it has answered a request, so work left running in the background
would freeze. Instead the upload's input files are copied to private Cloud
Storage (`inputs/<job id>/`), and a Cloud Task calls the worker service's
`POST /internal/jobs/<id>/run`. That request stays open while the job runs,
so Cloud Run keeps the worker busy (and billed) only for the job itself. The
worker service is not public: Cloud Run lets only the Cloud Tasks service
account in (deploy/google/setup.sh).
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

from fastapi import BackgroundTasks

from ..config import Settings
from ..store import STITCH_BUCKET, Store
from .digitizer import Workspace, run_digitize_job

log = logging.getLogger(__name__)

INPUTS_PREFIX = "inputs"
# Cloud Tasks allows an HTTP task up to 30 minutes.
TASK_DEADLINE_SECONDS = 1800
# Wake-up calls (wake_worker): at most one per this many seconds, however many
# customers start an order. Cloud Tasks refuses a second task with the same name.
WAKE_EVERY_SECONDS = 120
WAKE_DEADLINE_SECONDS = 60


def input_key(job_id: str, filename: str) -> str:
    return f"{INPUTS_PREFIX}/{job_id}/{filename}"


def start_job(job_id: str, ws: Workspace, *, settings: Settings, store: Store,
              background: BackgroundTasks, task_client=None) -> None:
    if settings.job_runner != "cloud_tasks":
        background.add_task(run_digitize_job, job_id)
        return

    for path in sorted(ws.input.iterdir()):
        store.upload(STITCH_BUCKET, input_key(job_id, path.name), path.read_bytes(),
                     "application/octet-stream")
    ws.remove()  # this API instance is done with it; the worker fetches the copy
    _create_task(job_id, settings, task_client)


def wake_worker(settings: Settings, client=None) -> bool:
    """Start a stitch worker while the customer is still filling in the order form.

    The worker scales to zero when idle, and starting one (the engine image,
    Inkscape, the first engine run) is part of what a customer waits for after
    pressing the button. This queues a call to the worker's `/internal/warm`, so
    by the time the order arrives an instance is up. One call per
    WAKE_EVERY_SECONDS at most (a named task); every failure is ignored: waking
    up is only ever a head start. True when a call was queued.
    """
    if settings.job_runner != "cloud_tasks" or not (
            settings.tasks_queue and settings.tasks_worker_url and settings.tasks_service_account):
        return False
    try:
        if client is None:
            from google.cloud import tasks_v2

            client = tasks_v2.CloudTasksClient()
        worker = settings.tasks_worker_url.rstrip("/")
        slot = int(time.time() // WAKE_EVERY_SECONDS)
        client.create_task(parent=settings.tasks_queue, task={
            "name": f"{settings.tasks_queue}/tasks/wake-{slot}",
            "http_request": {
                "http_method": "POST",
                "url": f"{worker}/internal/warm",
                "oidc_token": {"service_account_email": settings.tasks_service_account,
                               "audience": worker},
            },
            "dispatch_deadline": {"seconds": WAKE_DEADLINE_SECONDS},
        })
        return True
    except Exception as exc:  # AlreadyExists (someone woke it this slot), quota, anything
        log.info("worker wake-up not queued: %s", type(exc).__name__)
        return False


def _create_task(job_id: str, settings: Settings, client=None, path: str | None = None) -> None:
    """Queue a call to the worker. `path` is the worker route to call; left
    out, the digitize job's."""
    missing = [n for n, v in (("TASKS_QUEUE", settings.tasks_queue),
                              ("TASKS_WORKER_URL", settings.tasks_worker_url),
                              ("TASKS_SERVICE_ACCOUNT", settings.tasks_service_account)) if not v]
    if missing:
        raise RuntimeError(f"{', '.join(missing)} must be set when JOB_RUNNER=cloud_tasks")
    if client is None:
        from google.cloud import tasks_v2

        client = tasks_v2.CloudTasksClient()
    worker = settings.tasks_worker_url.rstrip("/")
    task = {
        "http_request": {
            "http_method": "POST",
            "url": worker + (path or f"/internal/jobs/{job_id}/run"),
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"job_id": job_id}).encode(),
            "oidc_token": {"service_account_email": settings.tasks_service_account,
                           "audience": worker},
        },
        "dispatch_deadline": {"seconds": TASK_DEADLINE_SECONDS},
    }
    client.create_task(parent=settings.tasks_queue, task=task)


def start_resize_job(file_id: str, *, settings: Settings, background: BackgroundTasks) -> None:
    """Run a stitch-file resize (services/tool_jobs.py). Its upload is already
    in private storage under tools/<id>/, so there is nothing to copy."""
    from .tool_jobs import run_resize_job

    if settings.job_runner != "cloud_tasks":
        background.add_task(run_resize_job, file_id)
        return
    _create_task(file_id, settings, path=f"/internal/tools/resize/{file_id}/run")


def start_studio_job(job_id: str, *, settings: Settings, background: BackgroundTasks) -> None:
    """Have the engine sew a design saved from the Design Studio (services/studio_job.py).
    Its files are already in private storage."""
    from .studio_job import run_studio_job

    if settings.job_runner != "cloud_tasks":
        background.add_task(run_studio_job, job_id)
        return
    _create_task(job_id, settings, path=f"/internal/studio/{job_id}/run")


def fetch_inputs(job: dict, ws: Workspace, store: Store) -> None:
    """Worker side: copy the upload's files back into a fresh workspace."""
    names = []
    if job.get("artwork_filename"):
        names.append("artwork" + Path(job["artwork_filename"]).suffix.lower())
    if job.get("custom_font_filename"):
        names.append("custom_font" + Path(job["custom_font_filename"]).suffix.lower())
    for name in names:
        dest = ws.input / name
        if not dest.exists():
            dest.write_bytes(store.download(STITCH_BUCKET, input_key(job["id"], name)))
