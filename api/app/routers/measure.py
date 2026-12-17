"""POST /api/measure-svg: how thick the shapes of an SVG are, before any job.

The upload form uses it to warn, before the customer waits for the engine,
that a design is too thin (or too wide) for 3D puff at the size they chose,
and to suggest a size that should work. It runs in the API, not the engine
worker, and takes well under a second for a normal logo.
"""
from __future__ import annotations

import re
import tempfile
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile

from ..services.shape_widths import design_bbox_mm, filled_shape_widths

router = APIRouter()

MAX_SVG_BYTES = 2 * 1024 * 1024  # bigger files skip the check; the engine still checks
_SHAPE_NO_ID = re.compile(rb"<(path|rect|circle|ellipse|polygon|polyline)\b(?![^>]*\sid=)")


def _with_ids(data: bytes) -> bytes:
    """Give every shape an id, as `document prep` does, so each one is measured."""
    n = iter(range(1, 1_000_000))
    return _SHAPE_NO_ID.sub(lambda m: b"<" + m.group(1) + b" id='m%d'" % next(n), data)


@router.post("/measure-svg")
def measure_svg(artwork: UploadFile = File(...)):
    data = artwork.file.read(MAX_SVG_BYTES + 1)
    if len(data) > MAX_SVG_BYTES:
        raise HTTPException(status_code=413, detail="This SVG is too large to check here.")
    with tempfile.TemporaryDirectory() as tmp:
        svg = Path(tmp) / "design.svg"
        svg.write_bytes(_with_ids(data))
        try:
            box = design_bbox_mm(svg)
            widths = filled_shape_widths(svg)
        except Exception as exc:  # noqa: BLE001  malformed or unusual SVG: no warning, engine decides
            raise HTTPException(status_code=422, detail="We couldn't measure this SVG.") from exc
    if box is None:
        raise HTTPException(status_code=422, detail="We couldn't find any shapes in this SVG.")
    return {
        "box_mm": [round(box[2] - box[0], 3), round(box[3] - box[1], 3)],
        # thickness of each filled shape at the file's own size
        "widths_mm": sorted(round(w["mean"], 3) for w in widths.values()),
    }
