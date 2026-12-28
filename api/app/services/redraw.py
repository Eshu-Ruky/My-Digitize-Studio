"""The AI redraw as the pipeline sees it: what the CLI's `artwork redraw` made of it.

The model (`vectorizer/`) answers a customer's picture with an SVG. The CLI
cleans that SVG for sewing and checks that it is still the same picture; the
rules and their tests are in the CLI repository (`trace/redraw.py`), shared
with Model Studio.
"""
from __future__ import annotations

import base64
import io
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image


class RedrawRefused(Exception):
    """The redraw can't be sewn or isn't the customer's picture; the picture is traced instead."""


@dataclass
class LetteringLine:
    """One rebuilt piece of lettering, for sewing it in a ready-digitized font instead.

    `box` and `letters` are where the customer's own letters are, in the
    drawing's units: `letters` is a yes/no picture of the region `region`
    (x0, y0, x1, y1), one pixel per unit.
    """
    id: str
    text: str
    fill: str
    style: str                    # "script", "condensed", "slab", "serif" or "sans"
    straight: bool                # one line, level, not on a curve
    box: tuple[float, float, float, float] | None = None
    region: tuple[int, int, int, int] | None = None
    letters: np.ndarray | None = None
    ids: list[str] = field(default_factory=list)   # its letters in the drawing, one shape each


@dataclass
class Redraw:
    svg: Path                     # the drawing to open
    shaded: bool = False          # a gradient with clearly different ends was made one colour
    lettering: list[dict] = field(default_factory=list)   # {"text", "font", "match", "recolored", ...}
    lines: list[LetteringLine] = field(default_factory=list)


def _line(row: dict) -> LetteringLine:
    letters = None
    if row.get("letters_png"):
        with Image.open(io.BytesIO(base64.b64decode(row["letters_png"]))) as im:
            letters = np.asarray(im.convert("L")) > 127
    return LetteringLine(id=row["id"], text=row["text"], fill=row["fill"], style=row["style"],
                         straight=row["straight"], box=tuple(row["box"]) if row["box"] else None,
                         region=tuple(row["region"]) if row["region"] else None, letters=letters, ids=row["ids"])


def clean(svg_text: str, artwork: Path, *, cli, work: Path, fonts_dir: Path, entry: dict) -> Redraw:
    """Clean the model's SVG and check it against the picture. Raises RedrawRefused.

    `entry` (the pipeline log's line for the redraw) gets the numbers either way.
    """
    raw, out, details = work / "redraw-raw.svg", work / "redraw.svg", work / "redraw-lines.json"
    raw.write_text(svg_text, encoding="utf-8")
    got = cli.run("artwork redraw", ["artwork", "redraw", "--redraw", str(raw), "--art", str(artwork),
                                     "--out", str(out), "--details", str(details), "--fonts-dir", str(fonts_dir)])
    lettering = [{k: v for k, v in row.items() if k != "ids"} for row in got.get("lettering") or []]
    entry.update(match=got.get("match"), worst_patch_miss=got.get("worst_patch_miss"),
                 lettering=lettering, colors=got.get("colors"))
    if not got.get("accepted"):
        raise RedrawRefused(got.get("reason") or "the redraw was refused")
    lines = [_line(row) for row in json.loads(details.read_text(encoding="utf-8"))["lines"]]
    return Redraw(svg=out, shaded=bool(got.get("shaded")), lettering=lettering, lines=lines)
