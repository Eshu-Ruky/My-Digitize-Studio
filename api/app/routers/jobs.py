"""Job status for the preview page, and the paid download."""
from __future__ import annotations

import hmac

from fastapi import APIRouter, Depends, Header, HTTPException, Query

from ..auth import Caller, get_caller
from ..config import get_settings
from ..store import PREVIEWS_BUCKET, STITCH_BUCKET, Store, get_store

router = APIRouter()

# Fields a client may see. Storage keys of stitch files, the guest token and
# the pipeline log never leave the API.
PUBLIC_FIELDS = ("id", "created_at", "status", "error_message", "mode", "output_format",
                 "target_width_mm", "target_height_mm", "artwork_filename", "artwork_kind",
                 "color_overrides", "text_params", "custom_font_filename", "vectorize_upgrade",
                 "stitch_metadata", "price_base_cents", "price_puff_cents", "price_vectorize_cents",
                 "price_total_cents", "currency", "is_paid")


def public_job(job: dict, store: Store) -> dict:
    out = {k: job.get(k) for k in PUBLIC_FIELDS}
    out["watermarked_preview_url"] = (store.public_url(PREVIEWS_BUCKET, job["preview_path"])
                                      if job.get("preview_path") else None)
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


@router.get("/jobs/{job_id}/download")
def download(
    job_id: str,
    bundle: bool = Query(default=False, description="Zip with every format and a thread list"),
    x_order_token: str | None = Header(default=None),
    caller: Caller = Depends(get_caller),
    store: Store = Depends(get_store),
):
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

    key = job.get("stitch_bundle_path") if bundle else job.get("stitch_file_path")
    if not key and bundle and (job.get("stitch_metadata") or {}).get("bundle_pending"):
        # the preview is published before the zip is made (services/digitizer.py run_digitize_job)
        raise HTTPException(status_code=409, detail="The all-formats zip is still being made. "
                                                    "Please try again in a few seconds.")
    if not key:
        raise HTTPException(status_code=404, detail="File not available")
    name = key.rsplit("/", 1)[-1]
    url = store.signed_url(STITCH_BUCKET, key, get_settings().signed_url_seconds, download_name=name)
    return {"url": url, "expires_in": get_settings().signed_url_seconds, "filename": name}
