"""Job status for the preview page, and the paid download."""
from __future__ import annotations

import hmac
import io
import zipfile
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response

from ..auth import Caller, get_caller
from ..config import get_settings
from ..services.digitizer import extra_key
from ..store import PREVIEWS_BUCKET, STITCH_BUCKET, Store, get_store, now_iso

router = APIRouter()

# Fields a client may see. Storage keys of stitch files, the guest token and
# the pipeline log never leave the API.
PUBLIC_FIELDS = ("id", "created_at", "status", "error_message", "mode", "output_format",
                 "target_width_mm", "target_height_mm", "artwork_filename", "artwork_kind",
                 "color_overrides", "text_params", "custom_font_filename", "vectorize_upgrade",
                 "stitch_metadata", "price_base_cents", "price_puff_cents", "price_vectorize_cents",
                 "price_total_cents", "currency", "is_paid", "progress")


def public_job(job: dict, store: Store) -> dict:
    out = {k: job.get(k) for k in PUBLIC_FIELDS}
    out["watermarked_preview_url"] = (store.public_url(PREVIEWS_BUCKET, job["preview_path"])
                                      if job.get("preview_path") else None)
    # the clock that created_at and the progress times were read from
    out["server_time"] = now_iso()
    return out


def owned_job(job_id: str, caller: Caller, store: Store) -> dict:
    job = store.get_job(job_id)
    if job is None or not caller.owns(job):
        # same answer for "missing" and "not yours"
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.get("/jobs/{job_id}")
def get_job(job_id: str, caller: Caller = Depends(get_caller), store: Store = Depends(get_store)):
    return public_job(owned_job(job_id, caller, store), store)


def paid_job(job_id: str, caller: Caller, store: Store, x_order_token: str | None) -> dict:
    """The job, if this caller may download it: its owner, or anyone holding the paid
    order's download token. 402 until it is paid (or claimed as the free design)."""
    job = store.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    allowed = caller.owns(job)
    if not allowed and x_order_token:
        order = store.paid_order_for_job(job_id)
        allowed = bool(order and hmac.compare_digest(order.get("download_token") or "", x_order_token))
    if not allowed:
        raise HTTPException(status_code=404, detail="Job not found")
    if not job.get("is_paid"):
        raise HTTPException(status_code=402, detail="This design hasn't been purchased yet.")
    return job


@router.get("/jobs/{job_id}/download")
def download(
    job_id: str,
    bundle: bool = Query(default=False, description="Zip with every format and a thread list"),
    extra: Literal["worksheet", "regular_thread"] | None = Query(
        default=None, description="The worksheet PDF, or the design spaced for 40 weight thread only"),
    x_order_token: str | None = Header(default=None),
    caller: Caller = Depends(get_caller),
    store: Store = Depends(get_store),
):
    job = paid_job(job_id, caller, store, x_order_token)
    meta = job.get("stitch_metadata") or {}
    if extra:
        key = extra_key(job_id, extra, job["output_format"]) if extra in (meta.get("extra_files") or []) else None
    else:
        key = job.get("stitch_bundle_path") if bundle else job.get("stitch_file_path")
    if not key and (bundle or extra) and meta.get("bundle_pending"):
        # the preview is published before the zip is made (services/digitizer.py run_digitize_job)
        raise HTTPException(status_code=409, detail=("This file is" if extra else "The all-formats zip is")
                            + " still being made. Please try again in a few seconds.")
    if not key:
        raise HTTPException(status_code=404, detail="File not available")
    name = key.rsplit("/", 1)[-1]
    url = store.signed_url(STITCH_BUCKET, key, get_settings().signed_url_seconds, download_name=name)
    return {"url": url, "expires_in": get_settings().signed_url_seconds, "filename": name}


@router.get("/jobs/{job_id}/studio-file")
def studio_file(
    job_id: str,
    caller: Caller = Depends(get_caller),
    store: Store = Depends(get_store),
):
    """The design's stitch file as bytes, for opening in the Design Studio (a fetch
    from the page, so a signed storage link would need bucket CORS). Free for the
    job's owner, paid or not: Ruky's rule (2026-12-21) is that uploading and editing
    are free and saving a machine file is what is paid, which the studio sends back
    through /api/studio/export. PES from the all-formats zip when it is ready,
    because PES keeps the thread colours; otherwise the job's own file."""
    job = owned_job(job_id, caller, store)
    if job.get("status") != "preview_ready":
        raise HTTPException(status_code=409, detail="This design isn't ready yet.")
    data, name = None, None
    if job.get("stitch_bundle_path"):
        with zipfile.ZipFile(io.BytesIO(store.download(STITCH_BUCKET, job["stitch_bundle_path"]))) as z:
            pes = next((n for n in z.namelist() if n.lower().endswith(".pes")), None)
            if pes:
                data, name = z.read(pes), pes.rsplit("/", 1)[-1]
    if data is None:
        key = job.get("stitch_file_path")
        if not key:
            raise HTTPException(status_code=404, detail="File not available")
        data, name = store.download(STITCH_BUCKET, key), key.rsplit("/", 1)[-1]
    return Response(content=data, media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{name}"',
                             "Cache-Control": "private, no-store"})
