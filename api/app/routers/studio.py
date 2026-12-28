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
import tempfile
import zipfile
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from ..auth import Caller, get_caller
from ..catalog import pricing_table
from ..config import get_settings
from ..pricing import SizeTooLarge, quote
from ..services.stitch_convert import (MAX_BYTES, READ_FORMATS, STUDIO_WRITE_FORMATS, ConvertError, color_sheet,
                                       compare, convert, draw_preview, read_design)
from ..services.watermark import watermark_png
from ..store import PREVIEWS_BUCKET, STITCH_BUCKET, Store, get_store

router = APIRouter()
log = logging.getLogger(__name__)

# Made here from the studio's file. HUS has no writer here: the studio sends its own HUS with the design.
BUNDLE_FORMATS = STUDIO_WRITE_FORMATS
OUTPUT_FORMATS = BUNDLE_FORMATS + ("hus",)
MAX_PREVIEW_BYTES = 6 * 1024 * 1024
MIN_SIDE_MM = 6.3  # the order form's smallest size (0.25 in)
HOOPING_NOTE = """

Hoopings: {n}. Sew them in number order. Each hooping starts with small
alignment crosses at its corners; line them up with the crosses already
sewn by the hooping before it, then sew the rest."""


def _bad(msg: str, status: int = 422) -> HTTPException:
    return HTTPException(status_code=status, detail=msg)


def _stem(name: str | None) -> str:
    stem = "".join(c if c.isalnum() or c in "-_ " else "_" for c in Path(name or "").stem).strip()[:80]
    return stem or "design"


MAX_HOOPINGS = 16
MAX_NAMES = 100


async def _read_upload(upload: UploadFile) -> bytes:
    raw = await upload.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise _bad("That design is too large.", 413)
    return raw


def _same_design(raw: bytes, ext: str, source) -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"design.{ext}"
        path.write_bytes(raw)
        try:
            result = read_design(path)
        except Exception:  # noqa: BLE001
            return False
    check = compare(source, result)
    return check["same_stitches"] and check["same_positions"]


def _every_format(data: bytes, src_name: str, brand: str):
    """Each format made here from one stitch file; convert() reads every result back and checks it."""
    files: dict[str, bytes] = {}
    convs = {}
    for fmt in BUNDLE_FORMATS:
        conv = convert(data, src_name, fmt, brand=brand, targets=BUNDLE_FORMATS)
        files[fmt], convs[fmt] = conv.data, conv
    return files, convs


@router.post("/studio/export")
async def studio_export(
    design: UploadFile = File(..., description="The studio's design as a stitch file (VP3: keeps true colours)"),
    preview: UploadFile | None = File(default=None, description="PNG picture of the design"),
    name: str | None = Form(default=None),
    output_format: Literal["dst", "pes", "exp", "jef", "vp3", "xxx", "hus"] = Form(default="pes"),
    hus: UploadFile | None = File(default=None, description="The same design as a HUS file the studio wrote"),
    hooping: list[UploadFile] = File(default=[], description="A design too big for one hoop: each hooping, in sewing order (VP3)"),
    hooping_hus: list[UploadFile] = File(default=[], description="The same hoopings as HUS files, in the same order"),
    team: list[UploadFile] = File(default=[], description="Team names: the design once per name (VP3)"),
    team_hus: list[UploadFile] = File(default=[], description="The same team-name files as HUS, in the same order"),
    team_name: list[str] = Form(default=[], description="The name in each team file, in the same order"),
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

    sheet_fmt = "pes" if output_format == "hus" else output_format
    try:
        files, convs = _every_format(data, f"{stem}.{src_ext}", settings.brand_name)
    except ConvertError as exc:
        raise _bad(str(exc), exc.status) from exc
    conv = convs[sheet_fmt]
    sheet, source = conv.sheet, conv.source
    fallback_png, colors = conv.preview_png, conv.preview_colors
    if hus is not None and hus.filename:
        hus_bytes = await _read_upload(hus)
        if not _same_design(hus_bytes, "hus", source):
            raise _bad("The HUS file does not match the design.")
        files["hus"] = hus_bytes
    if output_format == "hus":
        if "hus" not in files:
            raise _bad("Please send the design's HUS file too.")
        sheet = color_sheet(settings.brand_name, f"{stem}.{src_ext}", f"{stem}.hus", source, source)

    # A design bigger than the hoop: every hooping in every format (Design Studio, Export > Hooping).
    hoopings: list[dict[str, bytes]] = []
    if hooping:
        if not 2 <= len(hooping) <= MAX_HOOPINGS:
            raise _bad(f"Please send 2 to {MAX_HOOPINGS} hoopings.")
        if output_format == "hus" and len(hooping_hus) != len(hooping):
            raise _bad("Please send each hooping's HUS file too.")
        for i, part in enumerate(hooping):
            raw = await _read_upload(part)
            try:
                part_files, part_convs = _every_format(raw, f"{stem}-hooping-{i + 1}.vp3", settings.brand_name)
            except ConvertError as exc:
                raise _bad(f"Hooping {i + 1}: {exc}", exc.status) from exc
            if i < len(hooping_hus):
                hb = await _read_upload(hooping_hus[i])
                if not _same_design(hb, "hus", part_convs["pes"].source):
                    raise _bad(f"Hooping {i + 1}'s HUS file does not match it.")
                part_files["hus"] = hb
            hoopings.append(part_files)

    # Team names: the same design once per name (Design Studio, Export > Team names).
    names: list[tuple[str, dict[str, bytes]]] = []
    if team:
        if hooping:
            raise _bad("Send hoopings or team names, not both.")
        if not 2 <= len(team) <= MAX_NAMES or len(team_name) != len(team):
            raise _bad(f"Please send 2 to {MAX_NAMES} names, each with its file.")
        if output_format == "hus" and len(team_hus) != len(team):
            raise _bad("Please send each name's HUS file too.")
        used: dict[str, int] = {}
        for i, part in enumerate(team):
            slug = re.sub(r"[^A-Za-z0-9]+", "-", team_name[i]).strip("-")[:40] or "name"
            used[slug] = used.get(slug, 0) + 1
            if used[slug] > 1:
                slug = f"{slug}-{used[slug]}"
            raw = await _read_upload(part)
            try:
                part_files, part_convs = _every_format(raw, f"{stem}-{slug}.vp3", settings.brand_name)
            except ConvertError as exc:
                raise _bad(f"Name {i + 1}: {exc}", exc.status) from exc
            if i < len(team_hus):
                hb = await _read_upload(team_hus[i])
                if not _same_design(hb, "hus", part_convs["pes"].source):
                    raise _bad(f"The HUS file for name {i + 1} does not match it.")
                part_files["hus"] = hb
            names.append((slug, part_files))

    width_mm, height_mm = (round(v, 2) for v in source.size_mm)
    if min(width_mm, height_mm) < MIN_SIDE_MM:
        raise _bad("This design is too small to order: each side must be at least 0.25 in (6.35 mm).")
    try:
        table = pricing_table()
        cap = float(table["max_side_mm"]) if hoopings else float("inf")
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
        if hoopings:
            # the file to sew is the set of hoopings in the chosen format
            n = len(hoopings)
            stitch_key = f"{job_id}/{stem}-{n}-hoopings-{output_format}.zip"
            part = io.BytesIO()
            with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
                for i, pf in enumerate(hoopings):
                    z.writestr(f"{stem}-hooping-{i + 1}-of-{n}.{output_format}", pf[output_format])
                z.writestr(f"{stem}-threads.txt", sheet + HOOPING_NOTE.format(n=n))
            store.upload(STITCH_BUCKET, stitch_key, part.getvalue(), "application/zip")
        elif names:
            stitch_key = f"{job_id}/{stem}-{len(names)}-names-{output_format}.zip"
            part = io.BytesIO()
            with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
                for slug, pf in names:
                    z.writestr(f"{stem}-{slug}.{output_format}", pf[output_format])
                z.writestr(f"{stem}-threads.txt", sheet)
            store.upload(STITCH_BUCKET, stitch_key, part.getvalue(), "application/zip")
        else:
            stitch_key = f"{job_id}/{stem}.{output_format}"
            store.upload(STITCH_BUCKET, stitch_key, files[output_format], "application/octet-stream")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for fmt, blob in files.items():
                z.writestr(f"{stem}.{fmt}", blob)
            for i, pf in enumerate(hoopings):
                for fmt, blob in pf.items():
                    z.writestr(f"hoopings/{stem}-hooping-{i + 1}-of-{len(hoopings)}.{fmt}", blob)
            for slug, pf in names:
                for fmt, blob in pf.items():
                    z.writestr(f"names/{stem}-{slug}.{fmt}", blob)
            z.writestr(f"{stem}-threads.txt", sheet + (HOOPING_NOTE.format(n=len(hoopings)) if hoopings else ""))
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
            "hoopings": len(hoopings),
            "names": [n for n in team_name] if names else [],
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
