"""POST /api/studio/export: a design finished in the Design Studio becomes an order.

Ruky's rule (2026-12-21): uploading art and editing it in the studio are free;
saving a machine file is paid, and the first one is free (the same free-first-
design offer as the order form). The studio sends the design's stitches here as
a VP3 file it made itself (VP3 keeps the real thread colours; its PES keeps only
the nearest colour of the Brother chart), plus a picture of the design. We check the file, make
every format, and store it as a finished job with its price, so the existing
preview page, free claim, checkout and download all work unchanged.

The studio also sends the design itself. Then the files above are only the safety net: a job has
Ink/Stitch sew the design and replaces them (services/studio_job.py), and the preview page waits for it.
"""
from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile

from ..auth import Caller, get_caller
from ..catalog import pricing_table
from ..config import get_settings
from ..pricing import SizeTooLarge, quote
from ..services.job_queue import start_studio_job
from ..services.stitch_convert import MAX_BYTES, READ_FORMATS, ConvertError, draw_preview
from ..services.studio_job import (MAX_ENGINE_PARTS, Order, Part, keep_for_engine, make_part, metadata,
                                   store_files)
from ..services.watermark import watermark_png
from ..store import PREVIEWS_BUCKET, Store, get_store

router = APIRouter()
log = logging.getLogger(__name__)

MAX_PREVIEW_BYTES = 6 * 1024 * 1024
MIN_SIDE_MM = 6.3  # the order form's smallest size (0.25 in)


def _bad(msg: str, status: int = 422) -> HTTPException:
    return HTTPException(status_code=status, detail=msg)


def _stem(name: str | None) -> str:
    stem = "".join(c if c.isalnum() or c in "-_ " else "_" for c in Path(name or "").stem).strip()[:80]
    return stem or "design"


MAX_HOOPINGS = 16
MAX_NAMES = 100
MAX_PROJECT_BYTES = 20 * 1024 * 1024


async def _read_upload(upload: UploadFile, limit: int = MAX_BYTES) -> bytes:
    raw = await upload.read(limit + 1)
    if len(raw) > limit:
        raise _bad("That design is too large.", 413)
    return raw


@router.post("/studio/export")
async def studio_export(
    background: BackgroundTasks,
    design: UploadFile = File(..., description="The studio's design as a stitch file (VP3: keeps true colours)"),
    preview: UploadFile | None = File(default=None, description="PNG picture of the design"),
    name: str | None = Form(default=None),
    output_format: Literal["dst", "pes", "exp", "jef", "vp3", "xxx", "hus"] = Form(default="pes"),
    hooping: list[UploadFile] = File(default=[], description="A design too big for one hoop: each hooping, in sewing order (VP3)"),
    team: list[UploadFile] = File(default=[], description="Team names: the design once per name (VP3)"),
    team_name: list[str] = Form(default=[], description="The name in each team file, in the same order"),
    project: UploadFile | None = File(default=None, description="The design itself (tatami-project JSON), for the engine to sew"),
    hooping_project: list[UploadFile] = File(default=[], description="Each hooping as a design, in the same order"),
    team_project: list[UploadFile] = File(default=[], description="The design with each team name, in the same order"),
    session_token: str | None = Form(default=None),
    caller: Caller = Depends(get_caller),
    store: Store = Depends(get_store),
):
    settings = get_settings()
    token = session_token or caller.session_token
    if not caller.user_id and not (token and re.fullmatch(r"[A-Za-z0-9-]{16,128}", token)):
        raise _bad("A session token is required for guest exports.")

    data = await _read_upload(design)
    stem = _stem(name or design.filename)
    src_ext = Path(design.filename or "").suffix.lower().lstrip(".")
    if src_ext not in READ_FORMATS:
        raise _bad("Please send a stitch file.", 415)

    def part_of(raw: bytes, file_name: str, what: str = "") -> Part:
        try:
            part = make_part(raw, file_name, settings.brand_name)
        except ConvertError as exc:
            raise _bad(f"{what}{exc}", exc.status) from exc
        if output_format not in part.files:
            raise _bad(f"{what}We couldn't make a .{output_format.upper()} file of this design. "
                       "Please choose another format.")
        return part

    order = Order(stem, output_format, settings.brand_name, part_of(data, f"{stem}.{src_ext}"))

    # A design bigger than the hoop: every hooping in every format (Design Studio, Export > Hooping).
    if hooping:
        if not 2 <= len(hooping) <= MAX_HOOPINGS:
            raise _bad(f"Please send 2 to {MAX_HOOPINGS} hoopings.")
        for i, upload in enumerate(hooping):
            order.hoopings.append(part_of(await _read_upload(upload), f"{stem}-hooping-{i + 1}.vp3",
                                          f"Hooping {i + 1}: "))

    # Team names: the same design once per name (Design Studio, Export > Team names).
    if team:
        if hooping:
            raise _bad("Send hoopings or team names, not both.")
        if not 2 <= len(team) <= MAX_NAMES or len(team_name) != len(team):
            raise _bad(f"Please send 2 to {MAX_NAMES} names, each with its file.")
        used: dict[str, int] = {}
        for i, upload in enumerate(team):
            slug = re.sub(r"[^A-Za-z0-9]+", "-", team_name[i]).strip("-")[:40] or "name"
            used[slug] = used.get(slug, 0) + 1
            if used[slug] > 1:
                slug = f"{slug}-{used[slug]}"
            order.names.append((slug, part_of(await _read_upload(upload), f"{stem}-{slug}.vp3", f"Name {i + 1}: ")))

    # The designs themselves, for the engine: all of them or none.
    projects = [await _read_upload(p, MAX_PROJECT_BYTES)
                for p in [project, *hooping_project, *team_project] if p is not None and p.filename]
    use_engine = len(projects) == len(order.parts()) <= MAX_ENGINE_PARTS

    source = order.design.source
    width_mm, height_mm = (round(v, 2) for v in source.size_mm)
    if min(width_mm, height_mm) < MIN_SIDE_MM:
        raise _bad("This design is too small to order: each side must be at least 0.25 in (6.35 mm).")
    try:
        table = pricing_table()
        cap = float(table["max_side_mm"]) if order.hoopings else float("inf")
        q = quote(table, width_mm=min(width_mm, cap), height_mm=min(height_mm, cap),
                  mode="standard", vectorize_upgrade=False)
    except SizeTooLarge as exc:
        raise _bad(f"That size is too large: {exc}.") from exc

    picture = None
    if preview is not None and preview.filename:
        raw = await preview.read(MAX_PREVIEW_BYTES + 1)
        if len(raw) <= MAX_PREVIEW_BYTES and raw[:8] == b"\x89PNG\r\n\x1a\n":
            picture = raw
    if picture is None:
        conv = order.design.conversions["pes"]
        picture = conv.preview_png or draw_preview(source, conv.preview_colors)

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
        stored = store_files(store, job_id, order)
    except Exception as exc:
        log.exception("studio export %s could not be stored", job_id)
        store.update_job(job_id, {"status": "failed", "error_message": "We couldn't save your design."})
        raise HTTPException(status_code=503, detail="We couldn't save your design. Please try again.") from exc

    ready = {
        "preview_path": preview_key,
        **stored,
        "stitch_metadata": metadata(order, "studio", team_name),
        "price_base_cents": q.base_cents,
        "price_puff_cents": q.puff_cents,
        "price_vectorize_cents": q.vectorize_cents,
        "price_total_cents": q.total_cents,
        "currency": q.currency,
    }
    engine = False
    if use_engine:
        try:
            keep_for_engine(store, job_id, order, projects, team_name)
            store.update_job(job_id, {**ready, "status": "queued"})
            start_studio_job(job_id, settings=settings, background=background)
            engine = True
        except Exception:  # noqa: BLE001  the studio's own files are stored: use those
            log.exception("studio design %s could not be queued for the engine", job_id)
    if not engine:
        store.update_job(job_id, {**ready, "status": "preview_ready"})
    return {"job_id": job_id, "price_total_cents": q.total_cents, "currency": q.currency}
