"""POST /api/digitize: take the upload, create the job, start it (services/job_queue.py)."""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile

from ..auth import Caller, get_caller
from ..catalog import font_catalog, pricing_table
from ..config import get_settings
from ..pricing import SizeTooLarge, quote
from ..services.digitizer import FONT_EXTS, RASTER_EXTS, VECTOR_EXTS, Workspace
from ..services.job_queue import start_job, wake_worker
from ..services.svg_colors import normalize
from ..store import Store, get_store

router = APIRouter()
log = logging.getLogger(__name__)

MAX_TEXT_CHARS = 40
MIN_SIDE_MM = 6.3  # 0.25 in (6.35 mm) is the smallest the size boxes allow; a little slack for rounding


def _bad(msg: str) -> HTTPException:
    return HTTPException(status_code=422, detail=msg)


async def _save(upload: UploadFile, dest: Path, max_bytes: int) -> None:
    size = 0
    with dest.open("wb") as fh:
        while chunk := await upload.read(1024 * 1024):
            size += len(chunk)
            if size > max_bytes:
                fh.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(status_code=413, detail="That file is too large.")
            fh.write(chunk)


def _parse_colors(raw: str | None) -> dict[str, str]:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise _bad("color_overrides must be a JSON object") from exc
    if not isinstance(data, dict) or len(data) > 64:
        raise _bad("color_overrides must be a JSON object of up to 64 colours")
    out = {}
    for k, v in data.items():
        src, dst = normalize(str(k)), normalize(str(v))
        if not src or not dst:
            raise _bad(f"not a colour: {k} -> {v}")
        out[src] = dst
    return out


@router.post("/warm", status_code=202)
def warm():
    """The order form calls this when a customer picks a file or types lettering, so
    a stitch worker is starting while they choose the size and press the button
    (services/job_queue.py wake_worker). No body, nothing stored; one wake-up per
    two minutes reaches Google however many people call it."""
    return {"queued": wake_worker(get_settings())}


@router.post("/digitize", status_code=202)
async def create_job(
    background: BackgroundTasks,
    mode: Literal["standard", "3d_puff"] = Form(...),
    output_format: Literal["dst", "pes", "exp", "jef"] = Form(...),
    target_width_mm: float = Form(..., gt=0),
    target_height_mm: float = Form(..., gt=0),
    session_token: str | None = Form(default=None),
    artwork: UploadFile | None = File(default=None),
    custom_font: UploadFile | None = File(default=None),
    color_overrides: str | None = Form(default=None),
    text: str | None = Form(default=None),
    font_id: str | None = Form(default=None),
    font_source: Literal["builtin", "custom"] = Form(default="builtin"),
    text_height_mm: float | None = Form(default=None, gt=0),
    text_color: str | None = Form(default=None),
    letter_spacing_pct: float | None = Form(default=None),
    text_svg: str | None = Form(default=None),
    vectorize_upgrade: bool = Form(default=False),
    caller: Caller = Depends(get_caller),
    store: Store = Depends(get_store),
):
    settings = get_settings()
    token = session_token or caller.session_token
    if not caller.user_id and not (token and re.fullmatch(r"[A-Za-z0-9-]{16,128}", token)):
        raise _bad("A session token is required for guest uploads.")

    try:
        quote(pricing_table(), width_mm=target_width_mm, height_mm=target_height_mm,
              mode=mode, vectorize_upgrade=vectorize_upgrade)
    except SizeTooLarge as exc:
        raise _bad(f"That size is too large: {exc}.") from exc
    if min(target_width_mm, target_height_mm) < MIN_SIDE_MM:
        raise _bad("That size is too small: each side must be at least 0.25 in (6.35 mm).")

    # --- artwork ---------------------------------------------------------
    art_ext = None
    if artwork is not None and artwork.filename:
        art_ext = Path(artwork.filename).suffix.lower()
        if art_ext not in VECTOR_EXTS | RASTER_EXTS:
            raise _bad("Please upload SVG, PDF, EPS, PNG or JPG artwork.")
    else:
        artwork = None
    artwork_kind = None if art_ext is None else ("vector" if art_ext in VECTOR_EXTS else "raster")
    if artwork_kind != "raster" and vectorize_upgrade:
        vectorize_upgrade = False  # nothing to vectorize; never charge for it

    # --- text ------------------------------------------------------------
    text_params = None
    text = (text or "").strip()
    if text:
        if len(text) > MAX_TEXT_CHARS:
            raise _bad(f"Text can be up to {MAX_TEXT_CHARS} characters.")
        height = text_height_mm or 10.0
        if font_source == "custom":
            if custom_font is None or not custom_font.filename:
                raise _bad("Please upload the font file for your text.")
            if Path(custom_font.filename).suffix.lower() not in FONT_EXTS:
                raise _bad("Custom fonts must be .ttf or .otf files.")
            if mode == "3d_puff":
                raise _bad("Uploaded fonts sew as flat satin. Choose a 3D puff font from the list, "
                           "or switch to Standard Flat to use your own font.")
        else:
            catalog = font_catalog()
            font = catalog.fonts.get(font_id or "")
            if font is None:
                raise _bad("Please choose a font from the list.")
            if mode == "3d_puff":
                if not font.puff_compatible:
                    raise _bad(f"{font.family} can't be sewn as 3D puff. Choose one of the puff fonts.")
                lo, hi = catalog.puff_height_range_mm(font)
                if not (lo - 0.05 <= height <= hi + 0.05):
                    raise _bad(f"For 3D puff, {font.family} letters must be {lo:.0f}-{hi:.0f} mm tall.")
        color = normalize(text_color) if text_color else "#000000"
        if not color:
            raise _bad("Text color must be a colour like #1f3a5f.")
        text_params = {"text": text, "font_id": font_id if font_source == "builtin" else None,
                       "color": color,
                       "font_source": font_source, "height_mm": height,
                       "letter_spacing_pct": letter_spacing_pct}
    elif custom_font is not None and custom_font.filename:
        custom_font = None  # a font with nothing to set is ignored

    if artwork is None and text_params is None:
        raise _bad("Please upload artwork or type some text to stitch.")
    if text_svg and len(text_svg) > 500_000:
        text_svg = None

    # --- create the row, then save files ------------------------------------
    row = store.insert_job({
        "user_id": caller.user_id,
        "session_token": token,
        "mode": mode,
        "output_format": output_format,
        "target_width_mm": round(target_width_mm, 2),
        "target_height_mm": round(target_height_mm, 2),
        "artwork_filename": Path(artwork.filename).name[:200] if artwork else None,
        "artwork_kind": artwork_kind,
        "color_overrides": _parse_colors(color_overrides) if artwork_kind == "vector" else {},
        "text_params": text_params,
        "text_svg": text_svg,
        "custom_font_filename": (Path(custom_font.filename).name[:200]
                                 if text_params and font_source == "custom" and custom_font else None),
        "vectorize_upgrade": vectorize_upgrade,
    })
    job_id = row["id"]
    ws = Workspace.for_job(settings.jobs_root, job_id)
    max_bytes = settings.max_upload_mb * 1024 * 1024
    try:
        if artwork is not None:
            await _save(artwork, ws.input / f"artwork{art_ext}", max_bytes)
        if text_params and font_source == "custom" and custom_font is not None:
            await _save(custom_font, ws.input / f"custom_font{Path(custom_font.filename).suffix.lower()}",
                        max_bytes)
    except HTTPException:
        ws.remove()
        store.update_job(job_id, {"status": "failed", "error_message": "Upload too large."})
        raise

    try:
        start_job(job_id, ws, settings=settings, store=store, background=background)
    except Exception as exc:
        log.exception("could not start job %s", job_id)
        ws.remove()
        store.update_job(job_id, {"status": "failed",
                                  "error_message": "We couldn't start on your design. Please try again."})
        raise HTTPException(status_code=503, detail="We couldn't start on your design. Please try again.") from exc
    return {"job_id": job_id, "status": "queued"}
