"""The digitizer's decisions: what each shape is for, and how it should sew.

The engine sews what it is told and the CLI's tools run only when asked, so the
choices a person makes when digitizing by hand have to be made here. This
module reads the artwork the way a digitizer looks at it, by what shows once
the shapes are stacked, and decides per shape:

* its role: a fill, a border (only a thin rim shows round the shapes sewn over
  it), a line, or hidden (nothing shows, so nothing is sewn);
* for a border, the rim itself as geometry, so it can sew as a satin column
  after the shapes it surrounds instead of as a whole fill under them;
* the stitch direction of every fill.

It only reads geometry and writes SVG; `digitizer.py` runs the CLI.

Where the rules come from (2026-12-19 review, sources in the pull request):
* borders sew after their fill and stay true to the artwork (John Deer,
  Embroidery Legacy; Wilcom "Removing underlying stitching");
* one angle on every fill is what makes a file look auto-digitized; touching
  fills get different angles, the background sits near horizontal and the
  subject is angled so it catches the light and reads as raised (Jesse
  Elliott, Impressions "Digitizing Realistic Designs"; Wilcom auto-digitizing
  notes; embroidery-digitization skill, sections 3 and 16);
* the two halves of a mirrored design (a face, a crest) get mirrored angles.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

PX_PER_MM = 96 / 25.4

# A shape counts as showing nothing below this much visible thread.
HIDDEN_MM2 = 0.5
# A border's rim runs this far under the shapes sewn over it, so pull can't
# open a line of bare fabric at the join (0.5 mm: Wilcom's default overlap,
# and inside the CLI's 0.4-0.8 mm overlap margins).
BORDER_UNDERLAP_MM = 0.5
# The rim must be a satin's width (embroidery-digitization skill, section 2)
# and most of the drawn shape must be covered; otherwise it is a fill that
# happens to have shapes on it.
BORDER_MEAN_MAX_MM = 7.0
BORDER_INSCRIBED_MAX_MM = 9.0
BORDER_MIN_MEAN_MM = 0.8
BORDER_MAX_SHOWING = 0.6
# A stroke this wide is drawn as a line with body, so it sews as a satin
# column; thinner ones stay running stitch (skill, section 2: satin from 1 mm).
SATIN_STROKE_MIN_MM = 1.0
# Fill angles. The background lies nearly flat; other shapes pick the angle
# furthest from the fills they touch. None is a "machine angle" (0/45/90).
BACKGROUND_ANGLE = 20.0
ANGLE_CHOICES = (65.0, 110.0, 155.0, 20.0)
MIN_NEIGHBOUR_DEGREES = 30.0
# The left half's rows when a centred shape sews as two mirrored halves
# (the right half gets 180 minus this): a V that meets on the centre line.
CHEVRON_CHOICES = (150.0, 120.0, 30.0, 60.0)
SPLIT_MIN_HALF_MM = 4.0
SPLIT_SEAM_OVERLAP_MM = 0.5
ELONGATED = 1.6          # long side / short side of the tightest box
MIRROR_MATCH = 0.85      # overlap of a shape with its neighbour's mirror image
TOUCH_MM = 0.3
RIGHT_HALF = "_right"  # id suffix of the right half of a shape sewn as two halves


@dataclass
class Shape:
    id: str
    order: int
    color: str | None
    geom: object                 # shapely geometry in mm, document top-left origin, y down
    stroke_only: bool = False
    stroke_width_mm: float = 0.0
    subpaths: int = 1            # of a line; a satin drawn as two rails has two
    visible: object = None       # the part no later shape covers
    role: str = "fill"           # fill | border | line | hidden
    border_geom: object = None   # the rim to sew, for a border
    after: str | None = None     # a border sews right after this shape
    angle: float | None = None
    split_x: float | None = None  # sew as a left and a right half, mirrored angles
    why: str = ""

    def facts(self) -> dict:
        out = {"role": self.role, "why": self.why}
        if self.angle is not None:
            out["angle"] = self.angle
        if self.after:
            out["after"] = self.after
        if self.split_x is not None:
            out["split_down_the_middle"] = True
        return out


@dataclass
class Plan:
    shapes: list[Shape] = field(default_factory=list)

    def by_role(self, role: str) -> list[Shape]:
        return [s for s in self.shapes if s.role == role]

    @property
    def thick_lines(self) -> list[str]:
        """Single lines drawn with body: they sew as satin columns."""
        return [s.id for s in self.shapes if s.role == "line" and s.subpaths == 1
                and s.stroke_width_mm >= SATIN_STROKE_MIN_MM]

    @property
    def angles(self) -> dict[str, float]:
        out: dict[str, float] = {}
        for s in self.shapes:
            if s.angle is None:
                continue
            out[s.id] = s.angle
            if s.split_x is not None:
                out[s.id + RIGHT_HALF] = round((180 - s.angle) % 180, 1)
        return out

    @property
    def restructures(self) -> bool:
        return any(s.role in ("border", "hidden") or s.split_x is not None for s in self.shapes)

    def log(self) -> dict:
        return {s.id: s.facts() for s in self.shapes}


# ---------------------------------------------------------------------------
# Reading the artwork
# ---------------------------------------------------------------------------
def _polygon(el):
    """A filled SVG shape as a shapely polygon in mm (holes kept)."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    from svgelements import Path as SvgPath

    rings = []
    for sub in SvgPath(el).as_subpaths():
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
        return None
    # A subpath inside the shape built so far is a hole; any other adds area.
    rings.sort(key=lambda r: r.area, reverse=True)
    geom = rings[0]
    for r in rings[1:]:
        geom = geom.difference(r) if geom.buffer(1e-6).contains(r) else unary_union([geom, r])
    return None if geom.is_empty else geom


def _line(el, width_mm: float):
    """A stroked SVG shape as the band of thread it stands for."""
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    from svgelements import Path as SvgPath

    parts = []
    for sub in SvgPath(el).as_subpaths():
        sp = SvgPath(sub)
        length = sp.length(error=1e-2) or 0
        n = max(2, min(2000, int(length / 0.5)))
        pts = [sp.point(i / n) for i in range(n + 1)]
        pts = [(p.x / PX_PER_MM, p.y / PX_PER_MM) for p in pts if p is not None]
        if len(pts) >= 2:
            parts.append(LineString(pts).buffer(max(width_mm, 0.2) / 2, cap_style="flat"))
    return unary_union(parts) if parts else None


def read_shapes(svg_path: Path) -> list[Shape]:
    """Every visible filled or stroked shape with an id, in sewing order."""
    from svgelements import SVG, Path as SvgPath, Shape as SvgShape

    svg = SVG.parse(str(svg_path), reify=True, ppi=96)
    shapes: list[Shape] = []
    for el in svg.elements():
        if not isinstance(el, SvgShape):
            continue
        eid = el.values.get("id")
        if not eid:
            continue
        if str(el.values.get("visibility", "")) == "hidden" or el.values.get("display") == "none":
            continue
        filled = el.fill is not None and el.fill.value is not None and el.fill.alpha != 0
        stroked = el.stroke is not None and el.stroke.value is not None and el.stroke.alpha != 0
        geom, color, width = None, None, 0.0
        if filled:
            geom, color = _polygon(el), el.fill.hex
            if geom is None or geom.area < 0.5:
                # an open line carries SVG's default fill but encloses nothing
                geom, filled = None, False
        pieces = 1
        if geom is None and stroked:
            width = float(el.stroke_width or 0) / PX_PER_MM
            geom, color = _line(el, width), el.stroke.hex
            pieces = len(list(SvgPath(el).as_subpaths()))
        if geom is None or geom.is_empty:
            continue
        shapes.append(Shape(id=str(eid), order=len(shapes), color=(color or "").lower()[:7] or None,
                            geom=geom, stroke_only=not filled, stroke_width_mm=width, subpaths=pieces))
    return shapes


def widths(geom) -> tuple[float, float]:
    """(mean, inscribed) width in mm of the widest piece, as shape_widths.py."""
    import shapely

    pieces = list(getattr(geom, "geoms", [geom]))
    pieces = [p for p in pieces if not p.is_empty and p.area > 0]
    if not pieces:
        return 0.0, 0.0
    mean = max(2 * p.area / p.length for p in pieces)
    inscribed = max(2 * shapely.maximum_inscribed_circle(p, tolerance=0.05).length for p in pieces)
    return mean, inscribed


# ---------------------------------------------------------------------------
# Roles
# ---------------------------------------------------------------------------
def _covers(shape: Shape) -> bool:
    """Does stitching this shape hide what is under it? Fills and wide lines do."""
    return not shape.stroke_only or shape.stroke_width_mm >= SATIN_STROKE_MIN_MM


def assign_roles(shapes: list[Shape]) -> None:
    from shapely.ops import unary_union

    for s in shapes:
        later = [t.geom for t in shapes[s.order + 1:] if _covers(t)]
        cover = unary_union(later) if later else None
        s.visible = s.geom.difference(cover) if cover is not None else s.geom
        if s.stroke_only:
            s.role, s.why = "line", f"a {s.stroke_width_mm:.1f} mm line"
            continue
        if s.visible.is_empty or s.visible.area < HIDDEN_MM2:
            s.role, s.why = "hidden", "nothing of it shows under the shapes sewn over it"
            continue
        if cover is None or s.visible.area / s.geom.area > BORDER_MAX_SHOWING:
            continue
        mean, inscribed = widths(s.visible)
        if not (BORDER_MIN_MEAN_MM <= mean <= BORDER_MEAN_MAX_MM and inscribed <= BORDER_INSCRIBED_MAX_MM):
            continue
        # The rim, run a little under the shapes on top of it.
        rim = s.geom.difference(cover.buffer(-BORDER_UNDERLAP_MM)).buffer(0)
        rim = _drop_crumbs(rim)
        if rim.is_empty:
            continue
        touching = [t for t in shapes[s.order + 1:] if _covers(t) and t.geom.distance(s.visible) < TOUCH_MM]
        if not touching:
            continue
        s.role, s.border_geom, s.after = "border", rim, touching[-1].id
        s.why = (f"only a {mean:.1f} mm rim shows round the shapes on top of it: "
                 f"a satin border sewn after them, not a whole fill under them")


def _drop_crumbs(geom, min_mm2: float = 0.3):
    from shapely.ops import unary_union

    pieces = [p for p in getattr(geom, "geoms", [geom]) if p.geom_type == "Polygon" and p.area >= min_mm2]
    return unary_union(pieces) if pieces else geom.__class__()


# ---------------------------------------------------------------------------
# Fill angles
# ---------------------------------------------------------------------------
def _gap(a: float, b: float) -> float:
    """Degrees between two stitch directions (a line, so 0 and 180 are the same)."""
    d = abs(a - b) % 180
    return min(d, 180 - d)


def _long_axis(geom) -> tuple[float, float]:
    """(direction of the long side in engine degrees, long / short) of the tightest box.

    Engine angles run counter-clockwise on the page from "rows go left to
    right" (inkstitch lib/elements/fill_stitch.py `angle`); SVG y runs down, so
    dy is negated."""
    box = geom.minimum_rotated_rectangle
    if box.geom_type != "Polygon":
        return 0.0, 1.0
    pts = list(box.exterior.coords)
    edges = [(math.dist(pts[i], pts[i + 1]), pts[i], pts[i + 1]) for i in range(2)]
    edges.sort(key=lambda e: e[0], reverse=True)
    (long_len, a, b), (short_len, _, _) = edges
    if short_len < 1e-6:
        return 0.0, 99.0
    return math.degrees(math.atan2(-(b[1] - a[1]), b[0] - a[0])) % 180, long_len / short_len


def _mirror(geom, x0: float):
    from shapely import affinity

    return affinity.scale(geom, xfact=-1, yfact=1, origin=(x0, 0))


def _overlap(a, b) -> float:
    union = a.union(b).area
    return a.intersection(b).area / union if union else 0.0


def _splittable(geom, x0: float) -> bool:
    """Is each half of the shape still a fill's size (4 mm at its widest)?"""
    from shapely.geometry import box

    minx, miny, maxx, maxy = geom.bounds
    for half in (box(minx - 1, miny - 1, x0, maxy + 1), box(x0, miny - 1, maxx + 1, maxy + 1)):
        if widths(geom.intersection(half))[1] < SPLIT_MIN_HALF_MM:
            return False
    return True


def assign_angles(shapes: list[Shape]) -> None:
    """A stitch direction for every shape that will sew as a fill."""
    from shapely.ops import unary_union

    fills = [s for s in shapes if s.role == "fill"]
    if not fills:
        return
    design = unary_union([s.geom for s in shapes])
    minx, miny, maxx, maxy = design.bounds
    x0 = (minx + maxx) / 2

    def shown(s: Shape):
        return s.visible if s.visible is not None and not s.visible.is_empty else s.geom

    def touching(s: Shape) -> list[Shape]:
        return [t for t in fills if t is not s and shown(t).distance(shown(s)) < TOUCH_MM]

    # Mirror pairs and shapes that are their own mirror image.
    partner: dict[str, Shape] = {}
    own_mirror: set[str] = set()
    for s in fills:
        flipped = _mirror(shown(s), x0)
        if _overlap(flipped, shown(s)) >= MIRROR_MATCH:
            own_mirror.add(s.id)
            continue
        for t in fills:
            if t is not s and t.id not in partner and _overlap(flipped, shown(t)) >= MIRROR_MATCH:
                partner[s.id], partner[t.id] = t, s
                break
    mirrored_design = bool(partner)

    # The background: sewn first and most of the design's area.
    background = None
    first = fills[0]
    if first.geom.area >= 0.4 * (maxx - minx) * (maxy - miny) and len(fills) > 1:
        background = first

    def near_angles(s: Shape) -> list[float]:
        out = []
        for t in touching(s):
            if t.angle is not None:
                out.append(t.angle)
                if t.split_x is not None:
                    out.append((180 - t.angle) % 180)
        return out

    # In a mirrored design, the largest centred fill is its face.
    centred = [f for f in fills if f.id in own_mirror]
    face = max(centred, key=lambda f: shown(f).area) if mirrored_design and centred else None

    def settle(s: Shape, wanted: list[float], why: str) -> None:
        near = near_angles(s)
        best = max(wanted, key=lambda a: (min((_gap(a, n) for n in near), default=90.0) >= MIN_NEIGHBOUR_DEGREES,
                                          -wanted.index(a)))
        if near and min(_gap(best, n) for n in near) < MIN_NEIGHBOUR_DEGREES:
            best = max(wanted, key=lambda a: min(_gap(a, n) for n in near))
        s.angle, s.why = round(best % 180, 1), why

    # Largest first: big shapes set the look, small ones fit round them.
    for s in sorted(fills, key=lambda f: shown(f).area, reverse=True):
        if s.angle is not None:
            continue
        direction, stretch = _long_axis(shown(s))
        across = (direction + 90) % 180
        if mirrored_design and s is face and _splittable(shown(s), x0):
            # The face of a mirrored design: two halves whose rows mirror each
            # other and meet down the middle, as a digitizer sews an animal's
            # head, so the light falls the same way on both sides.
            settle(s, list(CHEVRON_CHOICES), "the main shape of a mirrored design: it sews as two halves "
                   "with mirrored rows that meet down the middle")
            s.split_x = x0
        elif mirrored_design and s.id in own_mirror:
            # A centred shape in a mirrored design must look the same on both
            # sides: rows level or upright, whichever differs from what it touches.
            flat_first = s is background or stretch < ELONGATED or direction > 45 and direction < 135
            settle(s, [0.0, 90.0] if flat_first else [90.0, 0.0],
                   "centred in a mirrored design: level or upright rows keep both sides alike")
            near = near_angles(s)
            if near and min(_gap(s.angle, n) for n in near) < MIN_NEIGHBOUR_DEGREES and _splittable(shown(s), x0):
                # Level and upright are both taken by fills it touches. Do what a
                # digitizer does with a face: sew it as two halves whose rows
                # mirror each other, meeting down the middle.
                settle(s, list(CHEVRON_CHOICES), "level and upright rows are both used by the fills it touches, "
                       "so it sews as two halves with mirrored rows that meet down the middle")
                s.split_x = x0
        elif s is background:
            settle(s, [BACKGROUND_ANGLE, 155.0], "the background lies nearly flat so the shapes on it stand out")
        elif stretch >= ELONGATED:
            settle(s, [across, (across + 45) % 180, (across - 45) % 180],
                   "rows run across the shape's long side: short, stable stitches")
        else:
            settle(s, list(ANGLE_CHOICES), "angled away from the fills it touches so light separates them")
        twin = partner.get(s.id)
        if twin is not None and twin.angle is None:
            twin.angle = round((180 - s.angle) % 180, 1)
            twin.why = f"mirror image of {s.id}, so its rows mirror too"


# ---------------------------------------------------------------------------
# The plan, and the artwork rewritten to match it
# ---------------------------------------------------------------------------
def plan_design(svg_path: Path) -> Plan:
    shapes = read_shapes(svg_path)
    assign_roles(shapes)
    assign_angles(shapes)
    return Plan(shapes)


def plan_design_bytes(svg: bytes) -> Plan:
    import tempfile

    with tempfile.NamedTemporaryFile(suffix=".svg") as tmp:
        tmp.write(svg)
        tmp.flush()
        return plan_design(Path(tmp.name))


def _path_d(geom) -> str:
    from shapely.geometry.polygon import orient

    parts = []
    for poly in getattr(geom, "geoms", [geom]):
        if poly.geom_type != "Polygon" or poly.is_empty:
            continue
        poly = orient(poly.simplify(0.02), sign=1.0)
        for ring in [poly.exterior, *poly.interiors]:
            pts = list(ring.coords)[:-1]
            if len(pts) < 3:
                continue
            parts.append("M" + " L".join(f"{x * PX_PER_MM:.3f},{y * PX_PER_MM:.3f}" for x, y in pts) + " Z")
    return " ".join(parts)


def _halves(geom, x0: float):
    """(left, right) halves of a shape cut on the centre line, each running a
    little past it so the two sets of rows meet without a gap."""
    from shapely.geometry import box

    minx, miny, maxx, maxy = geom.bounds
    lap = SPLIT_SEAM_OVERLAP_MM / 2
    left = _drop_crumbs(geom.intersection(box(minx - 1, miny - 1, x0 + lap, maxy + 1)).buffer(0))
    right = _drop_crumbs(geom.intersection(box(x0 - lap, miny - 1, maxx + 1, maxy + 1)).buffer(0))
    if left.is_empty or right.is_empty or not _path_d(left) or not _path_d(right):
        return None
    return left, right


def is_px_document(root) -> bool:
    """True when one user unit is one px, so coordinates here match the file's."""
    box = (root.get("viewBox") or "").replace(",", " ").split()
    if len(box) != 4:
        return root.get("width") is None and root.get("height") is None
    try:
        vw, vh = float(box[2]), float(box[3])
    except ValueError:
        return False

    def px(value: str | None, user: float) -> float | None:
        if value is None:
            return user
        value = value.strip()
        for unit, k in (("mm", PX_PER_MM), ("cm", PX_PER_MM * 10), ("in", 96.0), ("pt", 96 / 72), ("px", 1.0)):
            if value.endswith(unit):
                try:
                    return float(value[:-len(unit)]) * k
                except ValueError:
                    return None
        try:
            return float(value)
        except ValueError:
            return None

    w, h = px(root.get("width"), vw), px(root.get("height"), vh)
    return w is not None and h is not None and abs(w - vw) <= 0.01 * vw and abs(h - vh) <= 0.01 * vh


def restructure(svg: bytes, plan: Plan) -> tuple[bytes, list[str]]:
    """The artwork with every border redrawn as its rim and moved to sew after
    the shapes it surrounds, and hidden shapes removed. Returns (svg, ids
    changed). A shape under a transformed group is left as drawn: its
    coordinates here would not be the file's."""
    from lxml import etree

    root = etree.fromstring(svg)
    if not is_px_document(root):
        return svg, []
    by_id = {el.get("id"): el for el in root.iter() if isinstance(el.tag, str) and el.get("id")}

    def movable(el) -> bool:
        parent = el.getparent()
        while parent is not None:
            if parent.get("transform"):
                return False
            parent = parent.getparent()
        return True

    def take_out(el) -> None:
        parent = el.getparent()
        tail = el.tail
        prev = el.getprevious()
        parent.remove(el)
        if tail and tail.strip():
            if prev is not None:
                prev.tail = (prev.tail or "") + tail
            else:
                parent.text = (parent.text or "") + tail

    changed: list[str] = []
    for s in plan.shapes:
        el = by_id.get(s.id)
        if el is None:
            continue
        if s.role == "hidden":
            take_out(el)
            changed.append(s.id)
        elif s.role == "border":
            target = by_id.get(s.after or "")
            d = _path_d(s.border_geom)
            if target is None or not d or not movable(el) or not movable(target):
                s.role, s.why = "fill", "left as drawn (grouped with a transform)"
                continue
            ns = el.tag.split("}")[0] + "}" if "}" in el.tag else ""
            path = etree.Element(f"{ns}path")
            for key in ("id", "class", "style"):
                if el.get(key):
                    path.set(key, el.get(key))
            path.set("d", d)
            path.set("fill", s.color or el.get("fill") or "#000000")
            path.set("fill-rule", "evenodd")
            take_out(el)
            target.addnext(path)
            by_id[s.id] = path
            changed.append(s.id)
    for s in plan.shapes:
        el = by_id.get(s.id)
        if s.split_x is None or el is None or s.role != "fill":
            continue
        halves = _halves(s.geom, s.split_x)
        if halves is None or not movable(el):
            s.split_x, s.angle = None, 90.0
            s.why = "centred in a mirrored design: upright rows keep both sides alike"
            continue
        ns = el.tag.split("}")[0] + "}" if "}" in el.tag else ""
        made = []
        for suffix, half in zip(("", RIGHT_HALF), halves):
            path = etree.Element(f"{ns}path")
            for key in ("class", "style"):
                if el.get(key):
                    path.set(key, el.get(key))
            path.set("id", s.id + suffix)
            path.set("d", _path_d(half))
            path.set("fill", s.color or el.get("fill") or "#000000")
            path.set("fill-rule", "evenodd")
            made.append(path)
        el.addprevious(made[0])
        el.addprevious(made[1])
        take_out(el)
        changed.append(s.id)
    if not changed:
        return svg, []
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8"), changed
