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

Added from the digitizing rulebook (project document, 2026-12-20; entry
numbers in brackets so a rule can be traced to its sources):
* a fill sewn over another fill: the lower one is cut away under it, keeping
  only an overlap band at the edge, so the design doesn't stack layer on layer
  and turn stiff (B4, X7, Q3, O17); a satin sewn over a fill keeps the fill
  whole underneath (D9);
* a fill with satin columns sewn on top of it (letters, bars, details) turns
  its rows well away from their stitches, so the satin edges don't sink into
  the fill's rows (L23, O16);
* among the angles a rule allows, a fill takes one whose rows cross it in one
  piece, so it sews in as few sections as possible and no seam shows where
  two sections of rows meet (O14, X10).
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
# Broken rows (split_rows): scanned every 1 mm, at most 60 lines a shape;
# pieces shorter than a stitch don't count; shares within 10 % are equal.
SPLIT_SCAN_MM = 1.0
SPLIT_SCAN_ROWS = 60
SPLIT_MIN_PIECE_MM = 1.0
SPLIT_ROWS_STEP = 0.1
SPLIT_ROWS_BAD = 3   # 30 % of rows broken or more (in steps of SPLIT_ROWS_STEP)
# Cutting a fill away under a later fill. The band kept under the upper
# fill's edge: 1 mm (B4's highlight margin, the low end of B5's 1-2 mm). Only
# holes worth a cut are made: a small hole costs more travel round it than
# it saves (the CLI's auto-knockout found the same), and a cut that splits
# the lower fill into islands adds trims (O1), so neither is made.
CUT_OVERLAP_MM = 1.0
CUT_MIN_AREA_MM2 = 25.0
CUT_MIN_WIDTH_MM = 3.0
FILL_MIN_WIDTH_MM = 2.0   # D1: the shortest safe fill stitch
# Satin-sized shapes, as digitizer.py chooses them (SATIN_LIMITS_MM): mean and
# inscribed width in mm at or under which a filled shape sews as a satin.
SATIN_LIMIT_MM = (7.0, 9.0)
# A satin on top of a fill: how much it must overlap the fill to count, and
# the rows offered when its stitches already take the usual angles. 40 and
# 140 sit 40-50 degrees from both level and upright satin stitches (L23 turns
# the fill 45 degrees from upright letters) without landing on 45 itself.
SATIN_ON_TOP_MM2 = 1.0
SATIN_ON_TOP_SHARE = 0.5
LETTERING_MIN_SATINS = 3
CLEAR_OF_SATIN = (140.0, 40.0)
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
    satin: bool = False          # sews as a satin column (by width), not as a fill
    cut_geom: object = None      # a fill with the part under later fills cut away
    cut_under: list[str] = field(default_factory=list)  # the fills it is cut away under
    satins_on_top: list[str] = field(default_factory=list)
    why: str = ""

    @property
    def sew_geom(self):
        """The area that will be stitched (after any cut)."""
        return self.cut_geom if self.cut_geom is not None else self.geom

    def facts(self) -> dict:
        out = {"role": self.role, "why": self.why}
        if self.angle is not None:
            out["angle"] = self.angle
        if self.after:
            out["after"] = self.after
        if self.split_x is not None:
            out["split_down_the_middle"] = True
        if self.cut_geom is not None:
            out["cut_under"] = self.cut_under
            out["cut_mm2"] = round(self.geom.area - self.cut_geom.area, 1)
        if self.satins_on_top:
            out["satins_on_top"] = self.satins_on_top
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
        return any(s.role in ("border", "hidden") or s.split_x is not None or s.cut_geom is not None
                   for s in self.shapes)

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


def split_rows(geom, angle: float) -> float:
    """Share of a fill's rows at ``angle`` that the shape breaks into more than
    one piece. The engine sews a broken row's pieces in separate sections, and
    where two sections meet a seam shows (wolf cheek, 2026-12-21: 35 % of rows
    broken at 107 degrees and a line down the fill, none at 62). A digitizer
    sews a fill in as few sections as possible (O14)."""
    from shapely import affinity
    from shapely.geometry import LineString

    if geom is None or geom.is_empty:
        return 0.0
    # engine angles run counter-clockwise on the page, whose y runs down:
    # turning the shape by +angle lays its rows level
    g = affinity.rotate(geom, angle, origin="centroid")
    minx, miny, maxx, maxy = g.bounds
    step = max(SPLIT_SCAN_MM, (maxy - miny) / SPLIT_SCAN_ROWS)
    rows = broken = 0
    y = miny + step / 2
    while y < maxy:
        cut = g.intersection(LineString([(minx - 1, y), (maxx + 1, y)]))
        pieces = sum(1 for p in getattr(cut, "geoms", [cut]) if p.length >= SPLIT_MIN_PIECE_MM)
        if pieces:
            rows += 1
            broken += pieces > 1
        y += step
    return broken / rows if rows else 0.0


def mark_satins(shapes: list[Shape], satin_limit: tuple[float, float] = SATIN_LIMIT_MM) -> None:
    """Which shapes will sew as satin columns: lines with body, and filled
    shapes narrow enough (the same width rule digitizer.py applies after the
    plan). Borders are satins too, but sew round the edge, not on top."""
    for s in shapes:
        if s.role == "line":
            s.satin = s.stroke_width_mm >= SATIN_STROKE_MIN_MM
        elif s.role == "fill":
            mean, inscribed = widths(s.geom)
            s.satin = mean <= satin_limit[0] and inscribed <= satin_limit[1]


def _pieces(geom) -> list:
    return [p for p in getattr(geom, "geoms", [geom]) if p.geom_type == "Polygon" and not p.is_empty]


def assign_cuts(shapes: list[Shape], satin_limit: tuple[float, float] = SATIN_LIMIT_MM) -> None:
    """Cut each fill away under the fills sewn over it, keeping an overlap band.

    A digitizer doesn't sew a fill and then a second fill on top of it: two
    full layers make a stiff, board-like patch, break needles and cost
    stitches (X6, X7; a design is one layer, two where things overlap, three at
    most: Q3). The lower fill is cut out under the upper one, leaving a band
    under its edge so pull can't open a gap (B4, X2). A satin over a fill is
    different: it sews on the unbroken fill (D9), so satins never cut.
    """
    from shapely.ops import unary_union

    for s in shapes:
        if s.role != "fill" or s.satin:
            continue
        covers = [t for t in shapes[s.order + 1:] if t.role == "fill" and not t.satin
                  and t.geom.intersects(s.geom)]
        if not covers:
            continue
        cover = unary_union([t.geom for t in covers])
        inner = cover.buffer(-CUT_OVERLAP_MM)
        if inner.is_empty:
            continue
        under = s.geom.intersection(inner)
        holes = sorted((p for p in _pieces(under) if p.area >= CUT_MIN_AREA_MM2
                        and widths(p)[1] >= CUT_MIN_WIDTH_MM), key=lambda p: p.area, reverse=True)
        rest, made = s.geom, []
        for hole in holes:
            trial = _cut(rest, hole, cover)
            if trial is None or len(_pieces(trial)) > len(_pieces(s.geom)):
                continue   # it would fall apart into islands, each a trim (O1)
            mean, inscribed = widths(trial)
            if mean <= satin_limit[0] and inscribed <= satin_limit[1]:
                continue   # what's left would sew as a satin ring under the fill: keep it a fill
            rest = trial
            made.append(hole)
        if not made:
            continue
        hole = unary_union(made)
        s.cut_geom = rest
        s.cut_under = [t.id for t in covers if t.geom.intersects(hole)]
        s.why = (s.why + "; " if s.why else "") + (
            f"the {s.geom.area - rest.area:.0f} mm² under {', '.join(s.cut_under)} is cut away, "
            f"keeping a {CUT_OVERLAP_MM:g} mm overlap, so the fills don't stack")


def _cut(geom, hole, cover):
    """``geom`` less ``hole``, and less any strip the cut leaves narrower than a
    fill can sew (2 mm: D1) where the cover hides it anyway; None if nothing
    sensible is left."""
    rest = geom.difference(hole).buffer(0)
    k = FILL_MIN_WIDTH_MM / 2
    opened = rest.buffer(-k).buffer(k).intersection(rest)
    strips = rest.difference(opened).intersection(cover)
    if not strips.is_empty and strips.area > 0:
        rest = rest.difference(strips).buffer(0)
    rest = _drop_crumbs(rest)
    return None if rest.is_empty else rest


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

    # Satin columns sewn straight onto each fill, and the way their stitches
    # lie: across a long column. A compact satin's stitches can run any way,
    # so it counts only in a row of several, which is lettering: upright
    # stems with level stitches and level bars with upright ones (L23).
    on_top: dict[str, list[float]] = {}
    for s in fills:
        if s.satin:
            continue
        dirs: list[float] = []
        compact: list[str] = []
        for t in shapes[s.order + 1:]:
            if not t.satin or t.role not in ("fill", "line"):
                continue
            lying_on = t.geom.intersection(s.geom)
            if lying_on.area < SATIN_ON_TOP_MM2 or lying_on.area < SATIN_ON_TOP_SHARE * t.geom.area:
                continue   # it only meets the fill's edge: a neighbour, not a satin on it
            between = [u.geom for u in shapes[s.order + 1:t.order] if _covers(u) and u.geom.intersects(lying_on)]
            if between and lying_on.difference(unary_union(between)).area < SATIN_ON_TOP_SHARE * t.geom.area:
                continue   # it lies on something sewn over the fill (a pupil on an eye)
            direction, stretch = _long_axis(t.geom)
            if stretch >= ELONGATED:
                dirs.append((direction + 90) % 180)
                s.satins_on_top.append(t.id)
            else:
                compact.append(t.id)
        if len(compact) >= LETTERING_MIN_SATINS:
            dirs += [0.0, 90.0]
            s.satins_on_top += compact
        if dirs:
            on_top[s.id] = sorted({round(d, 1) for d in dirs})

    def near_angles(s: Shape) -> list[float]:
        out = list(on_top.get(s.id, []))
        for t in touching(s):
            if t.angle is not None:
                out.append(t.angle)
                if t.split_x is not None:
                    out.append((180 - t.angle) % 180)
        return out

    # In a mirrored design, the largest centred fill is its face.
    centred = [f for f in fills if f.id in own_mirror]
    face = max(centred, key=lambda f: shown(f).area) if mirrored_design and centred else None

    split_cache: dict[tuple[str, float], int] = {}

    def broken_rows(s: Shape, angle: float) -> int:
        key = (s.id, angle)
        if key not in split_cache:
            split_cache[key] = round(split_rows(s.geom, angle) / SPLIT_ROWS_STEP)
        return split_cache[key]

    def settle(s: Shape, wanted: list[float], why: str) -> None:
        near = near_angles(s)
        if s.id in on_top:
            # Satin stitches on top: the fill's rows keep well clear of them so
            # the satin edges don't sink between the rows (L23, O16).
            wanted = wanted + [a for a in CLEAR_OF_SATIN if a not in wanted]
            if min((_gap(a, n) for a in wanted[:1] for n in on_top[s.id]), default=90.0) < MIN_NEIGHBOUR_DEGREES:
                why += "; rows turned away from the satin stitches sewn on top of it"
        # Clear of its neighbours first; then the angle whose rows the shape
        # breaks least (each broken row is a seam where two sections of rows
        # meet: O14, X10); then the order the rule asked for.
        def rank(a: float, options: list[float]):
            return (min((_gap(a, n) for n in near), default=90.0) >= MIN_NEIGHBOUR_DEGREES,
                    -broken_rows(s, a), -options.index(a))

        best = max(wanted, key=lambda a: rank(a, wanted))
        if broken_rows(s, best) >= SPLIT_ROWS_BAD:
            # A seam would run through it: look past the rule's own angles.
            wider = wanted + [a for a in ANGLE_CHOICES + CLEAR_OF_SATIN if a not in wanted]
            best = max(wider, key=lambda a: rank(a, wider))
        if near and min(_gap(best, n) for n in near) < MIN_NEIGHBOUR_DEGREES:
            best = max(wanted, key=lambda a: min(_gap(a, n) for n in near))
        if broken_rows(s, best) < broken_rows(s, wanted[0]):
            why += "; turned so its rows aren't broken into separate sections"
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
def plan_design(svg_path: Path, satin_limit: tuple[float, float] = SATIN_LIMIT_MM) -> Plan:
    """``satin_limit``: (mean, inscribed) width in mm up to which a filled shape
    sews as a satin column; digitizer.py passes the order's own (puff allows
    wider columns)."""
    shapes = read_shapes(svg_path)
    assign_roles(shapes)
    mark_satins(shapes, satin_limit)
    assign_angles(shapes)
    assign_cuts(shapes, satin_limit)
    return Plan(shapes)


def plan_design_bytes(svg: bytes, satin_limit: tuple[float, float] = SATIN_LIMIT_MM) -> Plan:
    import tempfile

    with tempfile.NamedTemporaryFile(suffix=".svg") as tmp:
        tmp.write(svg)
        tmp.flush()
        return plan_design(Path(tmp.name), satin_limit)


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
        if s.cut_geom is None or s.split_x is not None or el is None or s.role != "fill":
            continue
        d = _path_d(s.cut_geom)
        if not d or not movable(el):
            s.cut_geom, s.cut_under = None, []
            continue
        ns = el.tag.split("}")[0] + "}" if "}" in el.tag else ""
        path = etree.Element(f"{ns}path")
        for key in ("id", "class", "style"):
            if el.get(key):
                path.set(key, el.get(key))
        path.set("d", d)
        path.set("fill", s.color or el.get("fill") or "#000000")
        path.set("fill-rule", "evenodd")
        el.addprevious(path)
        take_out(el)
        by_id[s.id] = path
        changed.append(s.id)
    for s in plan.shapes:
        el = by_id.get(s.id)
        if s.split_x is None or el is None or s.role != "fill":
            continue
        halves = _halves(s.sew_geom, s.split_x)
        if halves is None or not movable(el):
            s.split_x, s.angle, s.cut_geom, s.cut_under = None, 90.0, None, []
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
