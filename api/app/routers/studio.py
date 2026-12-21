"""POST /api/studio/export: a design finished in the Design Studio becomes an order.

Ruky's rule (2026-12-21): uploading art and editing it in the studio are free;
saving a machine file is paid, and the first one is free (the same free-first-
design offer as the order form). The studio sends the design's stitches here as
a VP3 file it made itself (VP3 keeps the real thread colours; its PES keeps only
the nearest colour of the Brother chart), plus a picture of the design. We check the file, make
every format, and store it as a finished job with its price, so the existing
preview page, free claim, checkout and download all work unchanged.
"""
from __future__ import annotations

import io
import logging
import re
import zipfile
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from ..auth import Caller, get_caller
from ..catalog import pricing_table
from ..config import get_settings
from ..pricing import SizeTooLarge, quote
from ..services.stitch_convert import MAX_BYTES, READ_FORMATS, ConvertError, convert, draw_preview
from ..services.watermark import watermark_png
from ..store import PREVIEWS_BUCKET, STITCH_BUCKET, Store, get_store

router = APIRouter()
log = logging.getLogger(__name__)

BUNDLE_FORMATS = ("dst", "pes", "exp", "jef")
MAX_PREVIEW_BYTES = 6 * 1024 * 1024
MIN_SIDE_MM = 6.3  # the order form's smallest size (0.25 in)


def _bad(msg: str, status: int = 422) -> HTTPException:
    return HTTPException(status_code=status, detail=msg)


def _stem(name: str | None) -> str:
    stem = "".join(c if c.isalnum() or c in "-_ " else "_" for c in Path(name or "").stem).strip()[:80]
    return stem or "design"


@router.post("/studio/export")
async def studio_export(
    design: UploadFile = File(..., description="The studio's design as a stitch file (VP3: keeps true colours)"),
    preview: UploadFile | None = File(default=None, description="PNG picture of the design"),
    name: str | None = Form(default=None),
    output_format: Literal["dst", "pes", "exp", "jef"] = Form(default="pes"),
    session_token: str | None = Form(default=None),
    caller: Caller = Depends(get_caller),
    store: Store = Depends(get_store),
):
    settings = get_settings()
    token = session_token or caller.session_token
    if not caller.user_id and not (token and re.fullmatch(r"[A-Za-z0-9-]{16,128}", token)):
        raise _bad("A session token is required for guest exports.")

    data = await design.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise _bad("That design is too large.", 413)
    stem = _stem(name or design.filename)
    src_ext = Path(design.filename or "").suffix.lower().lstrip(".")
    if src_ext not in READ_FORMATS:
        raise _bad("Please send a stitch file.", 415)

    # Every format from the studio's PES. convert() reads it back and checks it.
    files: dict[str, bytes] = {}
    sheet = ""
    try:
        for fmt in BUNDLE_FORMATS:
            conv = convert(data, f"{stem}.{src_ext}", fmt, brand=settings.brand_name)
            files[fmt] = conv.data
            if fmt == output_format:
                sheet, source = conv.sheet, conv.source
                fallback_png, colors = conv.preview_png, conv.preview_colors
    except ConvertError as exc:
        raise _bad(str(exc), exc.status) from exc

    width_mm, height_mm = (round(v, 2) for v in source.size_mm)
    if min(width_mm, height_mm) < MIN_SIDE_MM:
        raise _bad("This design is too small to order: each side must be at least 0.25 in (6.35 mm).")
    try:
        q = quote(pricing_table(), width_mm=width_mm, height_mm=height_mm, mode="standard", vectorize_upgrade=False)
    except SizeTooLarge as exc:
        raise _bad(f"That size is too large: {exc}.") from exc

    picture = None
    if preview is not None and preview.filename:
        raw = await preview.read(MAX_PREVIEW_BYTES + 1)
        if len(raw) <= MAX_PREVIEW_BYTES and raw[:8] == b"\x89PNG\r\n\x1a\n":
            picture = raw
    if picture is None:
        picture = fallback_png or draw_preview(source, colors)

    row = store.insert_job({
        "user_id": caller.user_id,
        "session_token": token,
        "mode": "standard",
        "output_format": output_format,
        "target_width_mm": width_mm,
        "target_height_mm": height_mm,
        "artwork_filename": f"{stem}.pes",
        "artwork_kind": "studio",
        "color_overrides": {},
        "text_params": None,
        "text_svg": None,
        "custom_font_filename": None,
        "vectorize_upgrade": False,
    })
    job_id = row["id"]
    try:
        preview_key = f"{job_id}/preview.png"
        store.upload(PREVIEWS_BUCKET, preview_key,
                     watermark_png(picture, f"PREVIEW · {settings.brand_name}"), "image/png")
        stitch_key = f"{job_id}/{stem}.{output_format}"
        store.upload(STITCH_BUCKET, stitch_key, files[output_format], "application/octet-stream")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for fmt, blob in files.items():
                z.writestr(f"{stem}.{fmt}", blob)
            z.writestr(f"{stem}-threads.txt", sheet)
        bundle_key = f"{job_id}/{stem}-all-formats.zip"
        store.upload(STITCH_BUCKET, bundle_key, buf.getvalue(), "application/zip")
    except Exception as exc:
        log.exception("studio export %s could not be stored", job_id)
        store.update_job(job_id, {"status": "failed", "error_message": "We couldn't save your design."})
        raise HTTPException(status_code=503, detail="We couldn't save your design. Please try again.") from exc

    stitches = source.block_stitches()
    stop_colors = source.colors or colors
    store.update_job(job_id, {
        "status": "preview_ready",
        "preview_path": preview_key,
        "stitch_file_path": stitch_key,
        "stitch_bundle_path": bundle_key,
        "stitch_metadata": {
            "source": "studio",
            "stitch_count": len(source.points),
            "width_mm": width_mm,
            "height_mm": height_mm,
            "color_stops": [{"index": i, "color": stop_colors[i] if i < len(stop_colors) else None,
                             "stitches": n} for i, n in enumerate(stitches)],
            "color_changes": max(0, source.blocks - 1),
            "trims": source.trims,
            "format": output_format,
            "mode": "standard",
            "lint_findings": [],
            "warnings": [],
        },
        "price_base_cents": q.base_cents,
        "price_puff_cents": q.puff_cents,
        "price_vectorize_cents": q.vectorize_cents,
        "price_total_cents": q.total_cents,
        "currency": q.currency,
    })
    return {"job_id": job_id, "price_total_cents": q.total_cents, "currency": q.currency}
