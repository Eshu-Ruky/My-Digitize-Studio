"""Free tools for stitch files. So far: POST /api/tools/convert.

Anyone can convert a file and see the result: the stitch drawing and the
same-as-original check come back in the answer. Downloading needs a free
account (Ruky, 2026-12-19). A converted file is kept for 24 hours in the
private bucket under tools/<id>/ and reached only through a signed URL; no
database row is written.
"""
from __future__ import annotations

import base64
import json
import re
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile

from ..auth import Caller, get_caller
from ..config import get_settings
from ..services import stitch_convert
from ..services.stitch_convert import ConvertError
from ..store import STITCH_BUCKET, Store, get_store, now_iso

router = APIRouter()

KEEP_HOURS = 24
_FILE_ID = re.compile(r"^[0-9a-f]{32}$")

# One visitor, one address: a free tool must not become a free batch service.
# Kept in memory, so it counts per server instance; enough to stop a script.
RATE_LIMIT = 30
RATE_WINDOW_SECONDS = 600
_hits: dict[str, list[float]] = {}
_hits_lock = threading.Lock()


def _client_address(request: Request) -> str:
    # Cloud Run appends the caller's address; earlier entries are the caller's own claim.
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


def _rate_limit(address: str) -> None:
    now = time.monotonic()
    with _hits_lock:
        recent = [t for t in _hits.get(address, []) if now - t < RATE_WINDOW_SECONDS]
        if len(recent) >= RATE_LIMIT:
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
            "max_mb": stitch_convert.MAX_BYTES // (1024 * 1024), "max_stitches": stitch_convert.MAX_STITCHES}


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


@router.get("/tools/files/{file_id}/download")
def download(
    file_id: str,
    sheet: bool = Query(default=False, description="The color sheet instead of the stitch file"),
    caller: Caller = Depends(get_caller),
    store: Store = Depends(get_store),
):
    if not caller.user_id:
        raise HTTPException(status_code=401, detail="Please sign in to download. It's free.")
    gone = HTTPException(status_code=404, detail="This file is no longer here. Converted files are kept "
                                                 f"for {KEEP_HOURS} hours. Please convert it again.")
    if not _FILE_ID.match(file_id):
        raise gone
    prefix = f"tools/{file_id}/"
    try:
        meta = json.loads(store.download(STITCH_BUCKET, prefix + "meta.json"))
        created = datetime.fromisoformat(meta["created_at"])
    except Exception as exc:  # noqa: BLE001  missing object, or one we did not write
        raise gone from exc
    if datetime.now(timezone.utc) - created > timedelta(hours=KEEP_HOURS):
        raise gone
    name = meta["sheet"] if sheet else meta["filename"]
    seconds = get_settings().signed_url_seconds
    url = store.signed_url(STITCH_BUCKET, prefix + name, seconds, download_name=name)
    return {"url": url, "expires_in": seconds, "filename": name}
