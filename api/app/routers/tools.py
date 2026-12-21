"""Free tools for stitch files: POST /api/tools/convert and /api/tools/resize.

Anyone can convert or resize a file and see the result: the stitch drawing
and the check against the original come back in the answer. Downloading needs
a free account (Ruky, 2026-12-19). A finished file is kept for 24 hours in the
private bucket under tools/<id>/ and reached only through a signed URL; no
database row is written.

A conversion is answered at once (no engine). A resize needs the stitch
engine, so it is queued like a digitize job and the page asks
GET /api/tools/resize/<id> until it is done (services/tool_jobs.py).
"""
from __future__ import annotations

import base64
import json
import logging
import re
import tempfile
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Request, UploadFile

from ..auth import Caller, get_caller
from ..config import get_settings
from ..services import stitch_convert, stitch_resize
from ..services.job_queue import start_resize_job
from ..services.stitch_convert import ConvertError
from ..services.tool_jobs import DONE, read_meta, write_meta
from ..store import STITCH_BUCKET, Store, get_store, now_iso

log = logging.getLogger(__name__)

router = APIRouter()

KEEP_HOURS = 24
_FILE_ID = re.compile(r"^[0-9a-f]{32}$")

# One visitor, one address: a free tool must not become a free batch service.
# Kept in memory, so it counts per server instance; enough to stop a script.
RATE_LIMIT = 30
# A resize runs the stitch engine for several seconds: fewer of those.
RESIZE_RATE_LIMIT = 10
RATE_WINDOW_SECONDS = 600
_hits: dict[str, list[float]] = {}
_hits_lock = threading.Lock()
# A resize that has not finished after this long is reported as failed.
RESIZE_GIVE_UP_SECONDS = 600


def _client_address(request: Request) -> str:
    # Cloud Run appends the caller's address; earlier entries are the caller's own claim.
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


def _rate_limit(address: str, limit: int | None = None, tool: str = "") -> None:
    limit = RATE_LIMIT if limit is None else limit
    now = time.monotonic()
    address = f"{tool}:{address}" if tool else address
    with _hits_lock:
        recent = [t for t in _hits.get(address, []) if now - t < RATE_WINDOW_SECONDS]
        if len(recent) >= limit:
            _hits[address] = recent
            raise HTTPException(status_code=429, detail="That's a lot of files in a short time. "
                                                        "Please try again in a few minutes.")
        recent.append(now)
        _hits[address] = recent
        if len(_hits) > 10_000:  # forget idle addresses
            for key in [k for k, v in _hits.items() if not v or now - v[-1] >= RATE_WINDOW_SECONDS]:
                del _hits[key]


@router.get("/tools/formats")
def formats():
    return {"read": list(stitch_convert.READ_FORMATS), "write": list(stitch_convert.WRITE_FORMATS),
            "max_mb": stitch_convert.MAX_BYTES // (1024 * 1024), "max_stitches": stitch_convert.MAX_STITCHES,
            "resize": {"min_scale": stitch_resize.MIN_SCALE, "max_scale": stitch_resize.MAX_SCALE,
                       "plain_min_scale": stitch_resize.PLAIN_MIN_SCALE,
                       "plain_max_scale": stitch_resize.PLAIN_MAX_SCALE,
                       "max_side_mm": stitch_resize.MAX_SIDE_MM}}


@router.post("/tools/convert")
def convert(
    request: Request,
    file: UploadFile = File(...),
    target: str = Form(...),
    store: Store = Depends(get_store),
):
    _rate_limit(_client_address(request))
    data = file.file.read(stitch_convert.MAX_BYTES + 1)
    try:
        result = stitch_convert.convert(data, file.filename or "", target, brand=get_settings().brand_name)
    except ConvertError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    if not result.check["ok"]:
        # Never hand over a file that is not the same embroidery.
        raise HTTPException(status_code=422, detail=(
            f"We converted this file, but the .{result.result.fmt.upper()} version did not match "
            "the original stitch for stitch, so we stopped. Please try another format."))

    file_id = uuid.uuid4().hex
    sheet_name = result.filename.rsplit(".", 1)[0] + "-colors.txt"
    prefix = f"tools/{file_id}/"
    store.upload(STITCH_BUCKET, prefix + result.filename, result.data, "application/octet-stream")
    store.upload(STITCH_BUCKET, prefix + sheet_name, result.sheet.encode(), "text/plain; charset=utf-8")
    meta = {"filename": result.filename, "sheet": sheet_name, "created_at": now_iso(), "tool": "convert"}
    store.upload(STITCH_BUCKET, prefix + "meta.json", json.dumps(meta).encode(), "application/json")

    return {
        "id": file_id,
        "filename": result.filename,
        "sheet_filename": sheet_name,
        "expires_in_hours": KEEP_HOURS,
        "source": {"filename": file.filename, **result.source.summary()},
        "result": result.result.summary(),
        "check": result.check,
        "notes": result.notes,
        "preview_colors": result.preview_colors,
        "preview": "data:image/png;base64," + base64.b64encode(result.preview_png).decode(),
    }


@router.post("/tools/inspect")
def inspect(request: Request, file: UploadFile = File(...)):
    """A stitch file's size, stitch count and drawing, for the resizer's size
    boxes. Nothing is stored."""
    _rate_limit(_client_address(request))
    data = file.file.read(stitch_convert.MAX_BYTES + 1)
    name = Path(file.filename or "").name
    try:
        source, colors, png = stitch_resize.inspect(data, name)
    except ConvertError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return {"source": {"filename": name, **source.summary(),
                       "thread_m": round(stitch_resize.thread_mm(source) / 1000, 2)},
            "has_colors": source.colors is not None, "preview_colors": colors,
            "preview": "data:image/png;base64," + base64.b64encode(png).decode()}


@router.post("/tools/resize", status_code=202)
def resize(
    request: Request,
    background: BackgroundTasks,
    file: UploadFile = File(...),
    target: str = Form(...),
    scale: float = Form(..., description="New size over the original: 1.5 is 150 %"),
    store: Store = Depends(get_store),
):
    """Check the upload, keep it and queue the resize. Answers at once with the
    file's figures; the page then asks GET /tools/resize/<id> for the outcome."""
    _rate_limit(_client_address(request), RESIZE_RATE_LIMIT, "resize")
    data = file.file.read(stitch_convert.MAX_BYTES + 1)
    name = Path(file.filename or "").name
    target = (target or "").lower().lstrip(".")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            source_path, source = stitch_resize.read_source(data, name, target, scale, Path(tmp))
    except ConvertError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc

    file_id = uuid.uuid4().hex
    settings = get_settings()
    store.upload(STITCH_BUCKET, f"tools/{file_id}/{source_path.name}", data, "application/octet-stream")
    meta = {"tool": "resize", "status": "queued", "created_at": now_iso(), "source_name": name,
            "source_key": source_path.name, "target": target, "scale": round(scale, 6),
            "source": {"filename": name, **source.summary()}}
    write_meta(store, file_id, meta)
    try:
        start_resize_job(file_id, settings=settings, background=background)
    except Exception as exc:  # noqa: BLE001  the queue refused it: say so now, not after a long wait
        log.exception("resize %s could not be queued", file_id)
        write_meta(store, file_id, {**meta, "status": "failed", "error": repr(exc)[:500],
                                    "message": "We couldn't start resizing your file. Please try again."})
        raise HTTPException(status_code=503, detail="We couldn't start resizing your file. "
                                                    "Please try again in a moment.") from exc
    return {"id": file_id, "status": "queued", "source": meta["source"], "target": target,
            "scale": meta["scale"], "expires_in_hours": KEEP_HOURS}


@router.get("/tools/resize/{file_id}")
def resize_status(file_id: str, store: Store = Depends(get_store)):
    gone = HTTPException(status_code=404, detail=_GONE)
    meta = read_meta(store, file_id) if _FILE_ID.match(file_id) else None
    if meta is None or meta.get("tool") != "resize":
        raise gone
    age = datetime.now(timezone.utc) - datetime.fromisoformat(meta["created_at"])
    if age > timedelta(hours=KEEP_HOURS):
        raise gone
    status = meta["status"]
    out = {"id": file_id, "status": status, "source": meta["source"], "target": meta["target"],
           "scale": meta["scale"], "expires_in_hours": KEEP_HOURS}
    if status == "ready":
        out.update(json.loads(store.download(STITCH_BUCKET, f"tools/{file_id}/result.json")))
    elif status == "limited":
        out.update({"message": meta["message"], "min_scale": meta["min_scale"], "max_scale": meta["max_scale"]})
    elif status == "failed":
        out["message"] = meta.get("message") or "Something went wrong on our side. Please try again."
    elif status not in DONE and age > timedelta(seconds=RESIZE_GIVE_UP_SECONDS):
        out.update({"status": "failed", "message": "Resizing this file took too long, so we stopped. "
                                                   "Please try again."})
    return out


_GONE = (f"This file is no longer here. Files from the free tools are kept for {KEEP_HOURS} hours. "
         "Please upload it again.")


@router.get("/tools/files/{file_id}/download")
def download(
    file_id: str,
    sheet: bool = Query(default=False, description="The color sheet instead of the stitch file"),
    caller: Caller = Depends(get_caller),
    store: Store = Depends(get_store),
):
    if not caller.user_id:
        raise HTTPException(status_code=401, detail="Please sign in to download. It's free.")
    gone = HTTPException(status_code=404, detail=_GONE)
    if not _FILE_ID.match(file_id):
        raise gone
    prefix = f"tools/{file_id}/"
    try:
        meta = json.loads(store.download(STITCH_BUCKET, prefix + "meta.json"))
        created = datetime.fromisoformat(meta["created_at"])
        # a resize has no file until it is ready
        name = meta["sheet"] if sheet else meta["filename"]
    except Exception as exc:  # noqa: BLE001  missing object, or one we did not write
        raise gone from exc
    if datetime.now(timezone.utc) - created > timedelta(hours=KEEP_HOURS):
        raise gone
    seconds = get_settings().signed_url_seconds
    url = store.signed_url(STITCH_BUCKET, prefix + name, seconds, download_name=name)
    return {"url": url, "expires_in": seconds, "filename": name}
