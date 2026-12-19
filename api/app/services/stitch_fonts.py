"""Set redrawn lettering in one of Ink/Stitch's own embroidery fonts when one fits.

Ink/Stitch ships about 140 fonts that were digitized by hand: every letter is
already satin columns with underlay, so they sew cleaner than letters planned
from an outline. The AI redraw (`redraw_svg.py`) knows what each line of
lettering says and where the customer's own letters are, so each line can be
tried in every font that sews at that size and the closest kept.

How a font is judged: the line is composed in a scratch project (`font
compose` is layout only, half a second), the satin columns are turned back into
a silhouette, the silhouette is laid over the customer's letters, and the share
of overlap (intersection over union) is the score. The built-in TTF the redraw
was rebuilt in got a score the same way, so the two can be compared; the
digitized font wins a near tie because it sews better.

What keeps a font out:

* its licence. A paid order is commercial use, so only fonts under the SIL
  Open Font License or in the public domain are used (about 100). Ten are
  non-commercial; the CC BY and BY-SA ones ask for credit or share-alike on
  what is made with them and are left out until someone decides otherwise.
* its size range. Each font sews only within its own scale limits; one that
  would have to be stretched past them is skipped.
* lettering on a curve or at an angle: `font compose` sets level lines only.
"""
from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .redraw_svg import LetteringLine

log = logging.getLogger(__name__)

PX_PER_MM = 96 / 25.4
SVG = "{http://www.w3.org/2000/svg}"
SATIN = "{http://inkstitch.org/namespace}satin_column"

MIN_MATCH = 0.45        # below this a font doesn't look like the customer's letters at all
NEAR_TIE = 0.05         # a digitized font this close behind the outline font is still preferred
MAX_CANDIDATES = 24
TRIAL_HEIGHT_MM = 10.0
TRIAL_AT_MM = (20.0, 50.0)
BLANK = ('<svg xmlns="http://www.w3.org/2000/svg" width="1133.86" height="377.95" '
         'viewBox="0 0 1133.86 377.95"></svg>')   # 300 x 100 mm in px; the CLI reads a unitless height
# Fonts that aren't lettering: pictures, borders, cross-stitch alphabets, monogram frames.
NOT_LETTERING = ("picto", "cross", "applique", "tartan", "monogram", "braille", "multicolor", "tricolore")

_FREE = re.compile(r"open font licen[sc]e|public domain|\bCC0\b", re.I)
_RESTRICTED = re.compile(r"non-?commercial|\bBY[- ]NC\b|personal use|\bBY[- ]ND\b|NoDerivs", re.I)


@dataclass
class FontChoice:
    font: str
    match: float
    height_mm: float
    at_mm: tuple[float, float]
    tiny: bool          # a font cut for very small letters: thin thread and needle


@lru_cache(maxsize=4)
def paid_work_fonts(fonts_dir: str) -> frozenset[str]:
    """Names of the shipped fonts whose licence allows use on a paid order."""
    allowed = set()
    root = Path(fonts_dir)
    if not root.is_dir():
        return frozenset()
    for folder in root.iterdir():
        licence = folder / "LICENSE"
        if not licence.is_file() or any(word in folder.name.lower() for word in NOT_LETTERING):
            continue
        text = licence.read_text(encoding="utf-8", errors="replace")
        if _FREE.search(text) and not _RESTRICTED.search(text):
            allowed.add(folder.name)
    return frozenset(allowed)


def silhouette(svg_path: Path, group_id: str):
    """The area a composed line of lettering covers, in the document's px, or None.

    Each satin column is two rails; the thread runs between them. Quads between
    matching points on the rails follow that, including round letters, where
    both rails are closed loops.
    """
    from lxml import etree
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    from svgelements import Path as SvgPath

    groups = [g for g in etree.parse(str(svg_path)).getroot().iter(f"{SVG}g") if g.get("id") == group_id]
    if not groups:
        return None
    quads = []
    for path in groups[0].iter(f"{SVG}path"):
        if (path.get(SATIN) or "").lower() != "true":
            continue
        if any(a.get("transform") for a in [path, *path.iterancestors()]):
            return None   # the CLI writes glyphs in place; anything else isn't measured here
        rails = [SvgPath(sub) for sub in SvgPath(path.get("d") or "").as_subpaths()][:2]
        if len(rails) < 2:
            continue
        n = max(12, min(400, int(max(r.length(error=1e-2) or 0 for r in rails))))
        a = [rails[0].point(i / n) for i in range(n + 1)]
        b = [rails[1].point(i / n) for i in range(n + 1)]
        for i in range(n):
            quad = Polygon([(a[i].x, a[i].y), (a[i + 1].x, a[i + 1].y), (b[i + 1].x, b[i + 1].y), (b[i].x, b[i].y)])
            quads.append(quad if quad.is_valid else quad.buffer(0))
    area = unary_union([q for q in quads if not q.is_empty]) if quads else None
    return None if area is None or area.is_empty else area


def overlap(area, line: LetteringLine) -> tuple[float, float]:
    """(share of overlap with the customer's letters, drawing units per px of `area`).

    The silhouette is centred on the customer's letters and tried twice, once as
    wide as they are and once as tall; the better fit counts.
    """
    x0, y0, x1, y1 = line.box
    rx0, ry0, rx1, ry1 = line.region
    gx0, gy0, gx1, gy1 = area.bounds
    if gx1 - gx0 <= 0 or gy1 - gy0 <= 0:
        return 0.0, 0.0
    letters = np.asarray(line.letters, dtype=bool)
    best = (0.0, 0.0)
    for k in ((x1 - x0) / (gx1 - gx0), (y1 - y0) / (gy1 - gy0)):
        # where the silhouette lands in drawing units, centred on the customer's letters
        dx = (x0 + x1) / 2 - k * (gx0 + gx1) / 2
        dy = (y0 + y1) / 2 - k * (gy0 + gy1) / 2
        # one picture big enough for both, so a font that overshoots the letters is counted as a miss
        left = min(rx0, int(np.floor(k * gx0 + dx)))
        top = min(ry0, int(np.floor(k * gy0 + dy)))
        right = max(rx1, int(np.ceil(k * gx1 + dx)))
        bottom = max(ry1, int(np.ceil(k * gy1 + dy)))
        if (right - left) * (bottom - top) > 16_000_000:
            continue
        theirs = np.zeros((bottom - top, right - left), dtype=bool)
        theirs[ry0 - top:ry1 - top, rx0 - left:rx1 - left] = letters
        picture = Image.new("1", (right - left, bottom - top), 0)
        draw = ImageDraw.Draw(picture)
        for poly in getattr(area, "geoms", [area]):
            if poly.geom_type != "Polygon":
                continue
            draw.polygon([(x * k + dx - left, y * k + dy - top) for x, y in poly.exterior.coords], fill=1)
            for hole in poly.interiors:
                draw.polygon([(x * k + dx - left, y * k + dy - top) for x, y in hole.coords], fill=0)
        ours = np.asarray(picture, dtype=bool)
        union = (ours | theirs).sum()
        score = float((ours & theirs).sum() / union) if union else 0.0
        if score > best[0]:
            best = (score, k)
    return best


def _compose_trial(make_runner, folder: Path, font: str, text: str, height_mm: float) -> tuple[dict, Path]:
    """Compose `text` alone in a scratch project; the CLI's answer and the SVG it wrote."""
    folder.mkdir(parents=True, exist_ok=True)
    svg = folder / "trial.svg"
    svg.write_text(BLANK)
    cli = make_runner(folder)
    project = str(folder / "trial.json")
    cli.run("document open", ["document", "open", "--project", project, "--svg", str(svg)])
    return cli.run("font compose", [
        "font", "compose", "--project", project, "--font", font, "--text", text,
        "--height-mm", f"{height_mm:g}", "--at-mm", f"{TRIAL_AT_MM[0]:g},{TRIAL_AT_MM[1]:g}"]), svg


def _try_font(make_runner, scratch: Path, font: str, line: LetteringLine) -> tuple[float, float, tuple] | None:
    """Compose the line in `font` at a trial size; (match, units per trial px, trial bounds)."""
    try:
        composed, svg = _compose_trial(make_runner, scratch / font, font, line.text, TRIAL_HEIGHT_MM)
        area = silhouette(svg, composed.get("group", ""))
    except Exception as exc:   # a font the CLI can't compose is just not a candidate
        log.info("font %s not tried for %r: %s", font, line.text, str(exc)[:200])
        return None
    if area is None:
        return None
    match, k = overlap(area, line)
    return (match, k, area.bounds) if k > 0 else None


def choose(line: LetteringLine, px_per_unit: float, outline_match: float, *, cli, make_runner,
           scratch: Path, fonts_dir: str) -> tuple[FontChoice | None, list[tuple]]:
    """The shipped font to sew `line` in, or None to keep its outline; and what was tried.

    `px_per_unit` is the document's px per drawing unit of the redraw (after
    `document resize`). `cli` talks to the job's project; `make_runner(folder)`
    gives a runner for scratch projects.
    """
    allowed = paid_work_fonts(fonts_dir)
    if not allowed or not line.straight or line.box is None or line.letters is None or not line.text.strip():
        return None, []
    width_mm = (line.box[2] - line.box[0]) * px_per_unit / PX_PER_MM
    height_mm = (line.box[3] - line.box[1]) * px_per_unit / PX_PER_MM
    suggested = cli.run("font suggest", [
        "font", "suggest", "--text", line.text, "--max-width-mm", f"{width_mm * 1.15:.1f}",
        "--max-height-mm", f"{height_mm * 1.5:.1f}", "--count", "50"], check=False).get("suggestions") or []
    keywords = {s["font"]: s.get("keywords") or [] for s in suggested if s.get("font") in allowed}
    names = list(keywords)[:MAX_CANDIDATES]
    if not names:
        return None, []
    with ThreadPoolExecutor(max_workers=4) as pool:
        trials = list(pool.map(lambda name: _try_font(make_runner, scratch, name, line), names))
    ranked = sorted(((t[0], name, t) for name, t in zip(names, trials) if t), reverse=True)
    tried = [(name, round(match, 2)) for match, name, _ in ranked]
    for match, name, (_, k, bounds) in ranked:
        if match < max(MIN_MATCH, outline_match - NEAR_TIE):
            break
        # trial px -> document px; geometry scales with --height-mm, about the baseline start
        grow = k * px_per_unit
        try:   # the CLI warns when this size is outside what the font was digitized for
            sized, _ = _compose_trial(make_runner, scratch / f"{name}-sized", name, line.text, TRIAL_HEIGHT_MM * grow)
        except Exception:
            continue
        if sized.get("warnings"):
            tried[[n for n, _ in tried].index(name)] = (name, f"{round(match, 2)}, wrong size")
            continue
        start = (TRIAL_AT_MM[0] * PX_PER_MM, TRIAL_AT_MM[1] * PX_PER_MM)
        centre = ((line.box[0] + line.box[2]) / 2 * px_per_unit, (line.box[1] + line.box[3]) / 2 * px_per_unit)
        at = (centre[0] - grow * ((bounds[0] + bounds[2]) / 2 - start[0]),
              centre[1] - grow * ((bounds[1] + bounds[3]) / 2 - start[1]))
        return FontChoice(font=name, match=round(match, 2), height_mm=round(TRIAL_HEIGHT_MM * grow, 2),
                          at_mm=(round(at[0] / PX_PER_MM, 2), round(at[1] / PX_PER_MM, 2)),
                          tiny="tiny" in keywords[name]), tried
    return None, tried


def colour_group(svg_path: Path, group_id: str, colour: str) -> None:
    """Give a composed line its thread colour (the fonts carry none, and Ink/Stitch sews that black)."""
    from lxml import etree

    tree = etree.parse(str(svg_path))
    for group in tree.getroot().iter(f"{SVG}g"):
        if group.get("id") != group_id:
            continue
        for path in group.iter(f"{SVG}path"):
            style = [d for d in (path.get("style") or "").split(";")
                     if d.strip() and d.split(":")[0].strip() not in ("stroke", "fill")]
            path.set("style", ";".join([*style, f"stroke:{colour}", "fill:none"]))
    tree.write(str(svg_path), xml_declaration=True, encoding="UTF-8")
