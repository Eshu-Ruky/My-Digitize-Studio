"""Make an AI redraw of a customer's picture fit to trace for embroidery.

The Unlimited-SVG model (`vectorizer/`) looks at a JPG or PNG and writes a new
SVG of it: clean shapes instead of JPG noise, and lettering it has *read*
rather than traced. That SVG is drawn for a screen, not for thread:

* it sits on the model's square canvas, with the picture in the middle;
* it shades with gradients, soft shadows and see-through highlights;
* lettering comes back as `<text>` in a font the model guessed (often wrong,
  and none of them are installed on the server), sometimes on a curve.

`clean_redraw` turns it into flat shapes only: the canvas is cropped to the
picture, each gradient becomes its average colour, shadows and faint overlays
are dropped, and every `<text>` is rebuilt as outlines in whichever built-in
font (`fonts/`) lies closest over the customer's own letters. The digitizer
then renders the result and traces it like any other picture, so colour
limits, overlap and sew order stay the tracer's job.

`agreement` is the safety check: how much of the redraw is the same colour as
the picture it was drawn from, overall and in its worst patch. The model can
move, recolour, leave out or invent a part (it did on two of six test logos),
and a customer's logo must not change, so the digitizer throws such a redraw
away and traces the picture as before.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np
from lxml import etree
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from .svg_colors import SAFE_PARSER, normalize

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_HREF = "{http://www.w3.org/1999/xlink}href"
CANVAS = 1024.0  # the model's viewBox when it writes none
# Never sewn, or a way to pull in something from outside the file.
DROP_TAGS = {"script", "foreignObject", "image", "style", "a", "animate", "animateTransform",
             "animateMotion", "set", "metadata", "title", "desc", "switch", "iframe", "video", "audio"}
FAINT_OPACITY = 0.5      # overlays fainter than this are shading, not a thread colour
SHADED_DISTANCE = 45.0   # a gradient whose stops differ by more is worth telling the buyer about
RECOLOR_DISTANCE = 60.0  # how far letters must stand out from their backing before their colour is trusted
SYSTEM_FONTS = (Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
                Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
                Path("/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"))


class RedrawRejected(Exception):
    """The redraw can't be used; the caller falls back to the plain trace."""


@dataclass
class CleanRedraw:
    svg: bytes
    width: float          # viewBox size of the cleaned drawing (the picture's own shape)
    height: float
    lettering: list[dict] = field(default_factory=list)   # {"text", "font", "recolored"}
    gradients_flattened: int = 0
    shaded: bool = False  # a gradient with clearly different ends was made one colour
    dropped: int = 0      # shadows, faint overlays and unsupported elements removed
    colors: int = 0       # distinct colours drawn (near-identical ones counted once)


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------
def _local(el) -> str:
    return etree.QName(el).localname if isinstance(el.tag, str) else ""


def _style(el) -> dict[str, str]:
    out = {}
    for decl in (el.get("style") or "").split(";"):
        if ":" in decl:
            k, v = decl.split(":", 1)
            out[k.strip().lower()] = v.strip()
    return out


def _own(el, name: str) -> str | None:
    return _style(el).get(name) or el.get(name)


def _inherited(el, name: str, default: str | None = None) -> str | None:
    while el is not None:
        value = _own(el, name)
        if value not in (None, "", "inherit"):
            return value
        el = el.getparent()
    return default


def _number(value: str | None, default: float = 0.0) -> float:
    m = re.match(r"\s*(-?\d*\.?\d+(?:e-?\d+)?)", value or "")
    return float(m.group(1)) if m else default


def _rgb(hex_color: str) -> tuple[int, int, int]:
    return tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))


def _hex(rgb) -> str:
    return "#" + "".join(f"{max(0, min(255, int(round(c)))):02x}" for c in rgb)


def _distance(a, b) -> float:
    return math.dist(a, b)


def _on_white(im: Image.Image) -> Image.Image:
    """RGB, with see-through pixels on white (as the model sees them)."""
    if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
        rgba = im.convert("RGBA")
        flat = Image.new("RGB", rgba.size, (255, 255, 255))
        flat.paste(rgba, mask=rgba.getchannel("A"))
        return flat
    return im.convert("RGB")


def picture_box(view_w: float, view_h: float, src_w: int, src_h: int) -> tuple[float, float, float, float]:
    """Where the customer's picture sits on the model's canvas (it is fitted and centred)."""
    scale = min(view_w / src_w, view_h / src_h)
    w, h = src_w * scale, src_h * scale
    return (view_w - w) / 2, (view_h - h) / 2, w, h


# ---------------------------------------------------------------------------
# gradients, shadows, unsafe elements
# ---------------------------------------------------------------------------
def _gradient_colors(root) -> tuple[dict[str, str], bool]:
    """Each gradient id -> its average colour. Also: was any of them real shading?"""
    flat, shaded = {}, False
    by_id = {el.get("id"): el for el in root.iter() if _local(el) in ("linearGradient", "radialGradient")
             and el.get("id")}

    def stops(el, seen=()):
        own = [s for s in el if _local(s) == "stop"]
        ref = (el.get("href") or el.get(XLINK_HREF) or "").lstrip("#")
        if not own and ref in by_id and ref not in seen:
            return stops(by_id[ref], (*seen, ref))
        return own

    for gid, el in by_id.items():
        colors = [c for c in (normalize(_own(s, "stop-color") or "#000000") for s in stops(el)) if c]
        if not colors:
            continue
        rgbs = [_rgb(c) for c in colors]
        flat[gid] = _hex(np.mean(rgbs, axis=0))
        if max(_distance(a, b) for a in rgbs for b in rgbs) > SHADED_DISTANCE:
            shaded = True
    return flat, shaded


_ANY_URL_RE = re.compile(r"url\(\s*['\"]?([^'\")]*)")
_URL_RE = re.compile(r"url\(\s*['\"]?#([^'\")\s]+)['\"]?\s*\)")


def _flatten_paint(root, flat: dict[str, str]) -> int:
    used = set()

    def swap(value: str) -> str:
        m = _URL_RE.search(value)
        if not m:
            return value
        used.add(m.group(1))
        # a pattern or a missing gradient has no colour to average: leave it unpainted
        return flat.get(m.group(1), "none")

    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        for attr in ("fill", "stroke"):
            if el.get(attr) and "url(" in el.get(attr):
                el.set(attr, swap(el.get(attr)))
        if el.get("style") and "url(" in el.get("style"):
            style = _style(el)
            for prop in ("fill", "stroke"):
                if "url(" in style.get(prop, ""):
                    style[prop] = swap(style[prop])
            el.set("style", ";".join(f"{k}:{v}" for k, v in style.items()))
    return len(used & set(flat))


def _strip(root) -> int:
    """Remove what can't be sewn or shouldn't be trusted. Returns how many drawn parts went."""
    dropped = 0
    for el in list(root.iter()):
        if not isinstance(el.tag, str):          # comments, processing instructions
            if el.getparent() is not None:
                el.getparent().remove(el)
            continue
        if el.getparent() is None:
            continue
        name = _local(el)
        opacity = min(_number(_own(el, "opacity"), 1.0), _number(_own(el, "fill-opacity"), 1.0))
        soft = _own(el, "filter") not in (None, "", "none")   # blurred shadows and glows
        if name in DROP_TAGS or name == "filter" or soft or opacity < FAINT_OPACITY:
            dropped += name not in DROP_TAGS and name != "filter"
            el.getparent().remove(el)
            continue
        for attr in list(el.attrib):
            value = el.get(attr)
            outside = "url(" in value and any(not m.startswith("#") for m in _ANY_URL_RE.findall(value))
            if (attr.lower().startswith("on") or outside
                    or (attr in ("href", XLINK_HREF) and not value.startswith("#"))):
                del el.attrib[attr]
    return dropped


# ---------------------------------------------------------------------------
# lettering -> outlines
# ---------------------------------------------------------------------------
@lru_cache(maxsize=32)
def _font(path: str):
    from fontTools.ttLib import TTFont
    font = TTFont(path, lazy=True)
    return font, font.getBestCmap(), font.getGlyphSet(), font["hmtx"], font["head"].unitsPerEm


def font_candidates(fonts_dir: Path) -> list[Path]:
    files = sorted((fonts_dir / "files").glob("*.ttf")) if (fonts_dir / "files").is_dir() else []
    return files + [p for p in SYSTEM_FONTS if p.exists()]


# When the customer's letters are too small or soft to tell fonts apart, go by the
# kind of font the model named: (words in its font-family, heavy fonts, lighter fonts).
FONT_KINDS = (
    (("script", "cursive", "brush", "hand", "lobster", "pacifico"), ("Lobster", "Pacifico"), ("DancingScript", "Lobster")),
    (("impact", "condensed", "narrow", "compressed", "anton", "oswald", "bebas"), ("Anton",), ("Oswald", "Anton")),
    (("slab", "rockwell", "courier", "mono", "typewriter", "college", "varsity"), ("AlfaSlabOne",), ("Graduate",)),
    (("times", "georgia", "garamond", "bodoni", "didot", "playfair", "roman"), ("PlayfairDisplay", "DejaVuSerif"),
     ("DejaVuSerif", "PlayfairDisplay")),
)
PLAIN_FONTS = (("DejaVuSans-Bold", "ArchivoBlack"), ("DejaVuSans", "Oswald"))
EVIDENCE_MATCH = 0.35   # overlap with the customer's letters needed to trust the font it points to


def _hinted_font(family: str, weight: str, fonts: list[Path]) -> list[Path]:
    """Fonts to try, best first, for the family and weight the model wrote."""
    family = (family or "").lower()
    heavy = weight.strip().lower() in ("bold", "bolder") or _number(weight, 400) >= 600
    wanted = None
    for words, bold, regular in FONT_KINDS:
        if any(w in family for w in words):
            wanted = bold if heavy else regular
            break
    if wanted is None:
        serif = "serif" in family.replace("sans-serif", "").replace("sans serif", "")
        wanted = (("PlayfairDisplay", "DejaVuSerif") if heavy else ("DejaVuSerif", "PlayfairDisplay")) if serif \
            else PLAIN_FONTS[0 if heavy else 1]
    ranked = [f for name in wanted for f in fonts if f.stem.startswith(name)]
    return ranked + [f for f in fonts if f not in ranked]


@dataclass
class _Run:
    """One line of lettering: where it goes and how it is fitted."""
    text: str
    size: float
    anchor: str
    x: float = 0.0
    y: float = 0.0
    length: float | None = None      # textLength
    stretch_glyphs: bool = False     # lengthAdjust="spacingAndGlyphs"
    spacing: float = 0.0             # letter-spacing
    curve: object | None = None      # svgelements.Path for <textPath>
    offset: float = 0.0              # startOffset along the curve


def _run_outline(run: _Run, font_path: Path) -> str | None:
    """SVG path data for the run set in this font, or None when the font lacks a letter."""
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen

    _, cmap, glyphs, hmtx, upm = _font(str(font_path))
    scale = run.size / upm
    names = []
    for ch in run.text:
        name = cmap.get(ord(ch))
        if name is None:
            if ch.isspace():
                name = cmap.get(32)
            if name is None:
                return None
        names.append(name)
    advances = [hmtx[n][0] * scale + run.spacing for n in names]
    natural = sum(advances) - run.spacing
    if natural <= 0:
        return None
    sx, gap = 1.0, 0.0
    if run.length and run.length > 0:
        if run.stretch_glyphs or len(names) < 2:
            sx = run.length / natural
        else:
            gap = (run.length - natural) / (len(names) - 1)
    width = natural * sx + gap * (len(names) - 1)
    start = {"middle": -width / 2, "end": -width}.get(run.anchor, 0.0)

    pen = SVGPathPen(glyphs, ntos=lambda v: f"{v:.2f}".rstrip("0").rstrip("."))
    cursor = start
    for name, advance in zip(names, advances):
        w = advance * sx
        if run.curve is None:
            matrix = (scale * sx, 0, 0, -scale, run.x + cursor, run.y)
        else:
            total = run.curve.length()
            if total <= 0:
                return None
            mid = run.offset + cursor + w / 2
            if not 0 <= mid <= total:       # SVG doesn't draw letters that fall off the curve
                cursor += w + gap
                continue
            t = mid / total
            p, a, b = run.curve.point(t), run.curve.point(max(0.0, t - 0.002)), run.curve.point(min(1.0, t + 0.002))
            angle = math.atan2(b.y - a.y, b.x - a.x)
            cos, sin = math.cos(angle), math.sin(angle)
            # glyph units (y up), centred on its own advance -> turned to the curve -> moved onto it
            half = w / 2
            matrix = (scale * sx * cos, scale * sx * sin, scale * sin, -scale * cos,
                      p.x - half * cos, p.y - half * sin)
        glyphs[name].draw(TransformPen(pen, matrix))
        cursor += w + gap
    return pen.getCommands() or None


def _outline_mask(d: str, box: tuple[int, int, int, int]) -> Image.Image:
    """The outline as a black-and-white picture of the region `box` (1 px per drawing unit)."""
    from svgelements import Path as SvgPath
    x0, y0, x1, y1 = box
    mask = Image.new("1", (x1 - x0, y1 - y0), 0)
    for sub in SvgPath(d).as_subpaths():
        sub = SvgPath(sub)
        n = max(8, min(400, int(sub.length(error=1e-2) / 2)))
        pts = [(p.x - x0, p.y - y0) for p in (sub.point(i / n) for i in range(n))]
        if len(pts) >= 3:
            layer = Image.new("1", mask.size, 0)
            ImageDraw.Draw(layer).polygon(pts, fill=1)
            mask = ImageChops.logical_xor(mask, layer)   # holes in letters stay open
    return mask


def _outline_bbox(d: str) -> tuple[float, float, float, float] | None:
    from svgelements import Path as SvgPath
    return SvgPath(d).bbox()


def _letters_in_source(source: np.ndarray, box) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
    """Split the customer's pixels in `box` into letters and what's behind them.

    Returns (letter mask, letter colour, backing colour); None when the region is one flat colour.
    """
    x0, y0, x1, y1 = box
    region = source[y0:y1, x0:x1].reshape(-1, 3).astype(np.float32)
    if len(region) < 16:
        return None
    # two colours: start from the darkest and lightest pixels, a few rounds of k-means
    lum = region @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    centers = np.stack([region[lum.argmin()], region[lum.argmax()]])
    for _ in range(6):
        nearest = np.linalg.norm(region[:, None] - centers[None], axis=2).argmin(axis=1)
        for k in (0, 1):
            if (nearest == k).any():
                centers[k] = region[nearest == k].mean(axis=0)
    if _distance(centers[0], centers[1]) < 30:
        return None
    letters = 0 if (nearest == 0).sum() <= (nearest == 1).sum() else 1   # lettering covers the smaller share
    mask = (nearest == letters).reshape(y1 - y0, x1 - x0)
    return mask, centers[letters], centers[1 - letters]


def _text_runs(el, defs_paths: dict) -> list[_Run]:
    """The lines of one <text>. Raises RedrawRejected for layouts not rebuilt here."""
    from svgelements import Path as SvgPath

    if el.get("rotate") or _own(el, "writing-mode"):
        raise RedrawRejected("rotated or vertical lettering")
    size = _number(_inherited(el, "font-size"), 16.0)
    anchor = _inherited(el, "text-anchor", "start")
    spacing = _number(_inherited(el, "letter-spacing"), 0.0)
    x = _number((el.get("x") or "0").replace(",", " ").split()[0])
    y = _number((el.get("y") or "0").replace(",", " ").split()[0])

    def fit(node):
        length = node.get("textLength")
        return (_number(length) if length else None,
                (node.get("lengthAdjust") or "spacing") == "spacingAndGlyphs")

    def squeeze(s: str | None) -> str:
        return re.sub(r"\s+", " ", s or "")

    runs: list[_Run] = []
    length, stretch = fit(el)
    lead = squeeze(el.text).strip()
    if lead:
        runs.append(_Run(lead, size, anchor, x, y, length, stretch, spacing))
    line = y
    for child in el:
        name = _local(child)
        content = squeeze("".join(child.itertext())).strip()
        if name == "textPath":
            ref = (child.get("href") or child.get(XLINK_HREF) or "").lstrip("#")
            if ref not in defs_paths:
                raise RedrawRejected("lettering on a curve that isn't in the file")
            curve = SvgPath(defs_paths[ref])
            start = child.get("startOffset") or "0"
            offset = curve.length() * _number(start) / 100 if start.strip().endswith("%") else _number(start)
            clen, cstretch = fit(child)
            if clen is None:
                clen, cstretch = length, stretch
            if content:
                runs.append(_Run(content, _number(_own(child, "font-size"), size), anchor, length=clen,
                                 stretch_glyphs=cstretch, spacing=spacing, curve=curve, offset=offset))
        elif name == "tspan":
            if not content:
                continue
            cx = _number(child.get("x"), x) if child.get("x") else x
            if child.get("y"):
                line = _number(child.get("y"))
            elif child.get("dy"):
                dy = child.get("dy").strip()
                line += _number(dy) * (size if dy.endswith("em") else 1.0)
            elif runs:
                raise RedrawRejected("lettering with mixed styles on one line")
            clen, cstretch = fit(child)
            runs.append(_Run(content, _number(_own(child, "font-size"), size), anchor, cx, line,
                             clen, cstretch, spacing))
        elif isinstance(child.tag, str):
            raise RedrawRejected(f"<{name}> inside lettering")
        if squeeze(child.tail).strip():
            raise RedrawRejected("lettering with mixed styles on one line")
    return runs


def _rebuild_lettering(root, source: np.ndarray | None, fonts: list[Path]) -> list[dict]:
    """Replace every <text> with outlines in the built-in font closest to the customer's letters."""
    texts = [el for el in root.iter() if _local(el) == "text"]
    if not texts:
        return []
    if not fonts:
        raise RedrawRejected("lettering, and no fonts to rebuild it with")
    defs_paths = {el.get("id"): el.get("d") for el in root.iter() if _local(el) == "path" and el.get("id")
                  and el.get("d")}
    report = []
    for el in texts:
        runs = _text_runs(el, defs_paths)
        parent = el.getparent()
        fill = normalize(_inherited(el, "fill", "#000000") or "") or "#000000"
        words = " ".join(r.text for r in runs)
        if not runs:
            parent.remove(el)
            continue

        ranked = _hinted_font(_inherited(el, "font-family", ""), _inherited(el, "font-weight", "400"), fonts)
        tried = []    # (overlap with the customer's letters, font, outline, what was found there)
        for font_path in ranked:
            outlines = [_run_outline(r, font_path) for r in runs]
            if any(o is None for o in outlines):
                continue
            d = " ".join(outlines)
            score, found = 0.0, None
            bbox = _outline_bbox(d) if source is not None else None
            if bbox is not None:
                h, w = source.shape[:2]
                pad = 0.15 * max(r.size for r in runs)
                box = (max(0, int(bbox[0] - pad)), max(0, int(bbox[1] - pad)),
                       min(w, int(math.ceil(bbox[2] + pad))), min(h, int(math.ceil(bbox[3] + pad))))
                if box[2] - box[0] >= 4 and box[3] - box[1] >= 4:
                    found = _letters_in_source(source, box)
                    if found is not None:
                        mine = np.asarray(_outline_mask(d, box), dtype=bool)
                        union = (mine | found[0]).sum()
                        score = float((mine & found[0]).sum() / union) if union else 0.0
            tried.append((score, font_path, d, found))
        if not tried:
            raise RedrawRejected(f"no built-in font has the letters of {words!r}")
        # `tried` starts with the model's kind of font; only clear evidence overrides it
        best = max(tried, key=lambda t: t[0])
        if best[0] < EVIDENCE_MATCH:
            best = tried[0]
        score, font_path, d, found = best

        recolored = False
        if found is not None:
            # The model sometimes gives lettering the colour of what's behind it, and the
            # word vanishes. The customer's own pixels say what colour the letters are.
            _, letters_rgb, backing_rgb = found
            mine = _rgb(fill)
            if (_distance(mine, backing_rgb) < _distance(mine, letters_rgb)
                    and _distance(letters_rgb, backing_rgb) > RECOLOR_DISTANCE):
                fill, recolored = _hex(letters_rgb), True

        path = etree.Element(f"{{{SVG_NS}}}path")
        path.set("d", d)
        path.set("fill", fill)
        if el.get("transform"):
            path.set("transform", el.get("transform"))
        path.tail = el.tail
        parent.replace(el, path)
        report.append({"text": words, "font": font_path.stem, "match": round(score, 2), "recolored": recolored})
    return report


def _count_colors(root) -> int:
    """Distinct paint colours left in the drawing; shades closer than a thread apart count once."""
    kept: list[tuple[int, int, int]] = []
    for el in root.iter():
        if not isinstance(el.tag, str) or _local(el) in ("svg", "g", "defs", "clipPath", "mask", "stop"):
            continue
        if any(_local(a) in ("defs", "clipPath", "mask") for a in el.iterancestors()):
            continue
        paints = [normalize(_inherited(el, "fill", "#000000") or "")]
        if _number(_inherited(el, "stroke-width", "1"), 1.0) >= 4:   # hairlines don't survive the trace
            paints.append(normalize(_inherited(el, "stroke", "") or ""))
        for paint in paints:
            if paint and all(_distance(_rgb(paint), k) > 25 for k in kept):
                kept.append(_rgb(paint))
    return len(kept)


# ---------------------------------------------------------------------------
# entry points
# ---------------------------------------------------------------------------
def clean_redraw(svg_text: str | bytes, source: Image.Image, fonts_dir: Path) -> CleanRedraw:
    """Flat, cropped, text-free SVG from the model's redraw of `source`."""
    data = svg_text.encode("utf-8") if isinstance(svg_text, str) else svg_text
    try:
        root = etree.fromstring(data, SAFE_PARSER)
    except etree.XMLSyntaxError as exc:
        raise RedrawRejected(f"not valid SVG: {exc}") from exc
    if _local(root) != "svg":
        raise RedrawRejected("not an SVG")

    view = [float(v) for v in re.split(r"[\s,]+", (root.get("viewBox") or "").strip()) if v]
    if len(view) != 4 or view[2] <= 0 or view[3] <= 0:
        view = [0.0, 0.0, _number(root.get("width"), CANVAS) or CANVAS, _number(root.get("height"), CANVAS) or CANVAS]
    bx, by, bw, bh = picture_box(view[2], view[3], *source.size)
    bx, by = bx + view[0], by + view[1]

    dropped = _strip(root)
    flat, shaded = _gradient_colors(root)
    flattened = _flatten_paint(root, flat)

    # The customer's picture laid over the drawing, 1 px per drawing unit, to check lettering against.
    canvas = None
    has_text = any(_local(el) == "text" for el in root.iter())
    if has_text and view[0] == 0 and view[1] == 0 and 256 <= max(view[2], view[3]) <= 4096:
        rgb = _on_white(source).resize((max(1, round(bw)), max(1, round(bh))), Image.BICUBIC)
        canvas = np.full((math.ceil(view[3]), math.ceil(view[2]), 3), 255, dtype=np.uint8)
        ox, oy = round(bx), round(by)
        canvas[oy:oy + rgb.height, ox:ox + rgb.width] = np.asarray(rgb)[:canvas.shape[0] - oy, :canvas.shape[1] - ox]
    lettering = _rebuild_lettering(root, canvas, font_candidates(fonts_dir))

    root.set("viewBox", f"{bx:g} {by:g} {bw:g} {bh:g}")
    root.set("width", f"{bw:g}")
    root.set("height", f"{bh:g}")
    if not any(_local(el) in ("path", "rect", "circle", "ellipse", "polygon", "polyline", "line")
               for el in root.iter() if not any(_local(a) in ("defs", "clipPath", "mask") for a in el.iterancestors())):
        raise RedrawRejected("nothing left to sew after cleaning")
    return CleanRedraw(svg=etree.tostring(root, xml_declaration=True, encoding="UTF-8"), width=bw, height=bh,
                       lettering=lettering, gradients_flattened=flattened,
                       shaded=shaded and flattened > 0, dropped=dropped, colors=_count_colors(root))


def agreement(source: Image.Image, redraw: Image.Image, size: int = 160, patch: int = 12) -> tuple[float, float]:
    """How well the redraw matches the picture it was drawn from.

    Returns (share of the picture that matches, share of the worst patch that
    doesn't). Both pictures are shrunk and softened first, so JPG noise, a pixel
    of misplacement and hair-thin outlines don't count. A pixel misses when its
    hue is different or it went from light to dark: a soft shadow that was
    dropped, or a gradient made one colour, keeps its hue and still matches,
    while a part the model moved, recoloured, left out or invented does not.
    The worst patch is what catches those: one wrong ear on an otherwise
    faithful logo barely moves the overall share.
    """
    def prepare(im: Image.Image) -> np.ndarray:
        im = _on_white(im)
        scale = size / max(im.size)
        im = im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))), Image.BOX)
        return np.asarray(im.filter(ImageFilter.GaussianBlur(1.0)).convert("YCbCr"), dtype=np.float32)

    a = prepare(source)
    b = prepare(redraw.resize(source.size, Image.BILINEAR) if redraw.size != source.size else redraw)
    miss = ((np.linalg.norm(a[..., 1:] - b[..., 1:], axis=2) >= 30.0)
            | (np.abs(a[..., 0] - b[..., 0]) >= 110.0)).astype(np.float32)
    k = min(patch, *miss.shape)
    total = np.pad(miss, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    patches = total[k:, k:] - total[:-k, k:] - total[k:, :-k] + total[:-k, :-k]
    return float(1.0 - miss.mean()), float(patches.max() / (k * k))
