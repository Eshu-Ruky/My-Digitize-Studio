"""How thick each filled shape in an SVG is, in mm.

Used to pick satin or fill before `tools shapes-to-satin` (the
embroidery-digitization skill: satin up to ~7 mm wide, fill beyond). Two
measures, because each fails somewhere on its own:

* `mean`: 2 x area / perimeter. A long stroke of width w gives ~w, so it reads
  letters and rings well; a square of side w gives only w/2.
* `inscribed`: diameter of the largest circle inside the shape. A rectangle's
  short side, but at a junction (the corner of an F or the bottom of a U) it
  reads up to ~1.4x the stroke width.

Measured on 2026-12-14 with the real engine: without this step a 100 x 56 mm
background rectangle was planned as one satin with 55 mm stitches; with the
inscribed circle alone, a 10.6 mm U stroke read 12.5 mm.
"""
from __future__ import annotations

from pathlib import Path

PX_PER_MM = 96 / 25.4


def filled_shape_widths(svg_path: Path) -> dict[str, dict[str, float]]:
    """{element id: {"mean": mm, "inscribed": mm}} for filled shapes."""
    import shapely
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    from svgelements import SVG, Path as SvgPath, Shape

    svg = SVG.parse(str(svg_path), reify=True, ppi=96)
    out: dict[str, float] = {}
    for el in svg.elements():
        if not isinstance(el, Shape):
            continue
        eid = el.values.get("id")
        if not eid or el.fill is None or el.fill.value is None or el.fill.alpha == 0:
            continue
        if str(el.values.get("visibility", "")) == "hidden" or el.values.get("display") == "none":
            continue
        path = SvgPath(el)
        rings = []
        for sub in path.as_subpaths():
            sp = SvgPath(sub)
            length = sp.length(error=1e-2) or 0
            n = max(16, min(2000, int(length / 0.5)))
            pts = [sp.point(i / n) for i in range(n + 1)]
            pts = [(p.x / PX_PER_MM, p.y / PX_PER_MM) for p in pts if p is not None]
            if len(pts) >= 4:
                ring = Polygon(pts).buffer(0)
                if not ring.is_empty:
                    rings.append(ring)
        if not rings:
            continue
        # A subpath inside the shape built so far is a hole; any other adds area.
        rings.sort(key=lambda r: r.area, reverse=True)
        geom = rings[0]
        for r in rings[1:]:
            geom = geom.difference(r) if geom.buffer(1e-6).contains(r) else unary_union([geom, r])
        if geom.is_empty or geom.area < 0.5:
            continue
        circle = shapely.maximum_inscribed_circle(geom, tolerance=0.05)
        out[str(eid)] = {
            "mean": round(2 * geom.area / geom.length, 2),
            "inscribed": round(2 * circle.length, 2),  # LineString centre -> boundary
        }
    return out


def design_bbox_mm(svg_path: Path) -> tuple[float, float, float, float] | None:
    """(x0, y0, x1, y1) in mm from the document's top-left, over every visible
    filled or stroked shape, strokes included. Used to place lettering under
    the artwork (`tools text-to-satin --cx-mm/--cy-mm` take the text's centre
    from the document's top-left edge)."""
    from svgelements import SVG, Shape

    svg = SVG.parse(str(svg_path), reify=True, ppi=96)
    boxes = []
    for el in svg.elements():
        if not isinstance(el, Shape):
            continue
        if el.values.get("display") == "none" or str(el.values.get("visibility", "")) == "hidden":
            continue
        has_fill = el.fill is not None and el.fill.value is not None
        has_stroke = el.stroke is not None and el.stroke.value is not None
        if not (has_fill or has_stroke):
            continue
        bb = el.bbox(with_stroke=has_stroke)
        if bb:
            boxes.append(bb)
    if not boxes:
        return None
    x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
    return x0 / PX_PER_MM, y0 / PX_PER_MM, x1 / PX_PER_MM, y1 / PX_PER_MM


def stitched_shapes_mm(svg_path: Path) -> dict[str, dict]:
    """{element id: {"shape", "colour", "line"}} for every visible shape, in document order.

    `shape` is its area (filled shapes) or its outline (stroked ones: a satin
    column's rails, a running stitch's line) as shapely geometry in mm from
    the document's top-left; `colour` its thread; `line` True when it has no
    area to fill; `points` its outlines as point lists. For finding which
    element a stitch belongs to (stray_threads).
    """
    from shapely.geometry import LineString, MultiLineString, Polygon
    from shapely.ops import unary_union
    from svgelements import SVG, Path as SvgPath, Shape

    out: dict[str, dict] = {}
    for el in SVG.parse(str(svg_path), reify=True, ppi=96).elements():
        if not isinstance(el, Shape) or not el.values.get("id"):
            continue
        if el.values.get("display") == "none" or str(el.values.get("visibility", "")) == "hidden":
            continue
        filled = el.fill is not None and el.fill.value is not None and el.fill.alpha != 0
        stroked = el.stroke is not None and el.stroke.value is not None
        if not (filled or stroked):
            continue
        lines = []
        for sub in SvgPath(el).as_subpaths():
            sp = SvgPath(sub)
            n = max(2, min(2000, int((sp.length(error=1e-2) or 0) / 1.0)))
            pts = [(p.x / PX_PER_MM, p.y / PX_PER_MM) for p in (sp.point(i / n) for i in range(n + 1)) if p is not None]
            if len(pts) >= 2:
                lines.append(pts)
        if not lines:
            continue
        shape = None
        if filled:
            rings = [Polygon(pts).buffer(0) for pts in lines if len(pts) >= 4]
            shape = unary_union([r for r in rings if not r.is_empty and r.area > 0])
            if shape.is_empty:
                shape = None      # an open line: SVG fills it black by default, but nothing is there to fill
        if shape is None:
            if not stroked:
                continue
            shape = MultiLineString([LineString(pts) for pts in lines])
        line = shape.geom_type == "MultiLineString"
        colour = el.stroke if line else el.fill
        out[str(el.values.get("id"))] = {"shape": shape, "colour": str(colour.hex).lower()[:7],
                                         "line": line, "points": lines}
    return out


def unsewable_satins(svg_path: Path, min_rail_mm: float = 0.3) -> list[str]:
    """Ids of satin columns the engine can't plan: fewer than two rails, or a rail
    with no length to speak of.

    `tools shapes-to-satin` can leave one where a letter's strokes meet (seen
    2026-12-19 inside an "&": two 0.03 mm rails). Ink/Stitch then fails the
    whole design ("point array must contain 0 or >1 elements"), so the sliver
    has to go before anything is sewn.
    """
    from lxml import etree
    from svgelements import Path as SvgPath

    bad = []
    for el in etree.parse(str(svg_path)).getroot().iter("{http://www.w3.org/2000/svg}path"):
        if (el.get("{http://inkstitch.org/namespace}satin_column") or "").lower() != "true" or not el.get("id"):
            continue
        if any(a.get("transform") for a in [el, *el.iterancestors()]):
            continue   # lengths below would be in the wrong units; the CLI writes its columns untransformed
        try:
            rails = [SvgPath(sub).length(error=1e-3) or 0.0 for sub in SvgPath(el.get("d") or "").as_subpaths()][:2]
        except Exception:
            rails = []
        if len(rails) < 2 or min(rails) / PX_PER_MM < min_rail_mm:
            bad.append(el.get("id"))
    return bad
