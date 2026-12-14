"""Will this lettering sew cleanly? Counters and letter gaps, from the font.

Two things go wrong with small or tight lettering, and both can be measured
from the font outline before anything is stitched:

* A counter (the hole inside A, e, o) that is too small closes up when the
  satin is pulled in (flat), or traps foam that won't tear out (3D puff:
  "avoid small counters", cli-anything-inkstitch skills/3d-puff/SKILL.md).
* Letters too close together run into each other, and in puff the foam
  between them crushes instead of tearing away.

The limits are starting points, not published numbers: flat counters under
1 mm (the CLI's P7-9a note saw 0.5 mm pull comp close the counters of 4 mm
text), puff counters under 3 mm (the puff column minimum: foam narrower than
the narrowest column that can cut it cleanly), letter gaps under 0.5 mm flat
and 1.5 mm puff. Confirm on a sew-out and adjust.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

LIMITS_MM = {
    "standard": {"counter": 1.0, "gap": 0.5},
    "3d_puff": {"counter": 3.0, "gap": 1.5},
}


@dataclass(frozen=True)
class LetteringFinding:
    kind: str  # "counter" | "gap"
    chars: str
    size_mm: float
    message: str


def _glyph_geometry(font, glyph_name: str, scale: float, dx: float):
    """Glyph outline as a shapely geometry in mm (y down), holes cut out."""
    import shapely
    from fontTools.pens.svgPathPen import SVGPathPen
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    from svgelements import Path as SvgPath

    glyphset = font.getGlyphSet()
    pen = SVGPathPen(glyphset)
    glyphset[glyph_name].draw(pen)
    d = pen.getCommands()
    if not d:
        return None
    rings = []
    for sub in SvgPath(d).as_subpaths():
        sp = SvgPath(sub)
        n = max(24, min(400, int((sp.length(error=1) or 0) / 8)))
        pts = [sp.point(i / n) for i in range(n + 1)]
        pts = [(dx + p.x * scale, -p.y * scale) for p in pts if p is not None]
        if len(pts) >= 4:
            poly = Polygon(pts).buffer(0)
            if not poly.is_empty:
                rings.append(poly)
    if not rings:
        return None
    rings.sort(key=lambda r: r.area, reverse=True)
    geom = rings[0]
    for r in rings[1:]:
        geom = geom.difference(r) if geom.buffer(1e-6).contains(r) else unary_union([geom, r])
    return shapely.make_valid(geom)


def _cap_height_units(font) -> float:
    os2 = font["OS/2"] if "OS/2" in font else None
    cap = getattr(os2, "sCapHeight", 0) if os2 else 0
    if cap:
        return float(cap)
    from fontTools.pens.boundsPen import BoundsPen
    gs = font.getGlyphSet()
    pen = BoundsPen(gs)
    gs[font.getBestCmap()[ord("H")]].draw(pen)
    return float(pen.bounds[3] - pen.bounds[1]) if pen.bounds else font["head"].unitsPerEm * 0.7


def check_lettering(font_path: Path, text: str, cap_height_mm: float, mode: str,
                    letter_spacing_pct: float | None = None, script: bool = False) -> list[LetteringFinding]:
    """Findings for counters and, except in script fonts (whose letters join
    on purpose), for the gaps between neighbouring letters."""
    import shapely
    from fontTools.ttLib import TTFont

    limits = LIMITS_MM[mode]
    font = TTFont(str(font_path))
    cmap = font.getBestCmap() or {}
    scale = cap_height_mm / _cap_height_units(font)
    hmtx = font["hmtx"]
    extra = cap_height_mm * (letter_spacing_pct or 0) / 100

    findings: list[LetteringFinding] = []
    placed: list[tuple[str, object]] = []
    x = 0.0
    seen_counters: set[str] = set()
    for ch in text:
        name = cmap.get(ord(ch))
        if name is None:
            continue
        if not ch.isspace():
            geom = _glyph_geometry(font, name, scale, x)
            if geom is not None and not geom.is_empty:
                placed.append((ch, geom))
                if ch not in seen_counters:
                    seen_counters.add(ch)
                    polys = getattr(geom, "geoms", [geom])
                    for poly in polys:
                        for hole in getattr(poly, "interiors", []):
                            hp = shapely.Polygon(hole)
                            if hp.area < 0.01:
                                continue
                            d = 2 * shapely.maximum_inscribed_circle(hp, tolerance=0.02).length
                            if d < limits["counter"]:
                                findings.append(LetteringFinding("counter", ch, round(d, 2), _counter_msg(ch, d, mode)))
        else:
            placed.append((ch, None))
        x += hmtx[name][0] * scale + extra

    for (a, ga), (b, gb) in ([] if script else zip(placed, placed[1:])):
        if ga is None or gb is None:
            continue
        gap = ga.distance(gb)
        if gap < limits["gap"]:
            findings.append(LetteringFinding("gap", a + b, round(gap, 2), _gap_msg(a, b, gap, mode)))
    return findings


def _counter_msg(ch: str, d: float, mode: str) -> str:
    if mode == "3d_puff":
        return (f'The opening inside "{ch}" is only {d:.1f} mm across. Foam can stay trapped in openings that '
                "small. Make the letters larger or choose a font with more open letters.")
    return (f'The opening inside "{ch}" is only {d:.1f} mm across and may fill in when stitched. '
            "Make the letters larger for a cleaner result.")


def _gap_msg(a: str, b: str, gap: float, mode: str) -> str:
    what = "touch" if gap <= 0.05 else f"are only {gap:.1f} mm apart"
    if mode == "3d_puff":
        return (f'"{a}" and "{b}" {what}. Puff letters need about 1.5 mm between them so the foam tears '
                "away cleanly. Add letter spacing or make the letters larger.")
    return f'"{a}" and "{b}" {what} and may run together when stitched. Add a little letter spacing.'
