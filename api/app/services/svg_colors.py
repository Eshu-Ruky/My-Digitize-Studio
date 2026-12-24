"""Find and replace colours in an SVG.

Mirrors web/lib/svg-colors.ts: the browser shows the swatches and sends
`{"#old": "#new"}`; this applies the same mapping before the CLI opens the
file. Colours are read from `fill`, `stroke`, `stop-color` and `color`
attributes, the same properties inside `style` attributes, and `<style>`
blocks (Illustrator exports put fills in CSS classes).
"""
from __future__ import annotations

import re

from lxml import etree

COLOR_PROPS = ("fill", "stroke", "stop-color", "color")
HEX_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_RGB_RE = re.compile(r"^rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)$", re.I)
_CSS_DECL_RE = re.compile(r"(?P<prop>(?<![\w-])(?:fill|stroke|stop-color|color))\s*:\s*(?P<val>[^;}\"']+)", re.I)

# The handful of named colours design tools actually write.
NAMED = {
    "black": "#000000", "white": "#ffffff", "red": "#ff0000", "green": "#008000",
    "blue": "#0000ff", "yellow": "#ffff00", "navy": "#000080", "gray": "#808080",
    "grey": "#808080", "orange": "#ffa500", "purple": "#800080", "maroon": "#800000",
    "silver": "#c0c0c0", "gold": "#ffd700", "pink": "#ffc0cb", "brown": "#a52a2a",
}

SAFE_PARSER = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False,
                              remove_comments=False)


def normalize(value: str) -> str | None:
    """Return `#rrggbb` for a CSS colour, or None for none/url()/currentColor/unknown."""
    v = value.strip().lower()
    if v.endswith("!important"):
        v = v[: -len("!important")].strip()
    if HEX_RE.match(v):
        if len(v) == 4:
            v = "#" + "".join(c * 2 for c in v[1:])
        return v
    m = _RGB_RE.match(v)
    if m:
        r, g, b = (min(255, int(x)) for x in m.groups())
        return f"#{r:02x}{g:02x}{b:02x}"
    return NAMED.get(v)


def _clean_map(mapping: dict[str, str]) -> dict[str, str]:
    out = {}
    for k, v in mapping.items():
        src, dst = normalize(k), normalize(v)
        if src and dst and src != dst:
            out[src] = dst
    return out


def _swap_css(text: str, mapping: dict[str, str], found: set[str]) -> str:
    def repl(m: re.Match) -> str:
        norm = normalize(m.group("val"))
        if norm:
            found.add(norm)
            if norm in mapping:
                return f"{m.group('prop')}:{mapping[norm]}"
        return m.group(0)

    return _CSS_DECL_RE.sub(repl, text)


def _walk(root: etree._Element, mapping: dict[str, str]) -> set[str]:
    found: set[str] = set()
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        for prop in COLOR_PROPS:
            val = el.get(prop)
            if val is None:
                continue
            norm = normalize(val)
            if norm:
                found.add(norm)
                if norm in mapping:
                    el.set(prop, mapping[norm])
        style = el.get("style")
        if style:
            el.set("style", _swap_css(style, mapping, found))
        if etree.QName(el).localname == "style" and el.text:
            el.text = _swap_css(el.text, mapping, found)
    return found


def parse(svg_bytes: bytes) -> etree._Element:
    return etree.fromstring(svg_bytes, parser=SAFE_PARSER)


def list_colors(svg_bytes: bytes) -> list[str]:
    return sorted(_walk(parse(svg_bytes), {}))


def apply_color_overrides(svg_bytes: bytes, mapping: dict[str, str]) -> bytes:
    """Replace every occurrence of each source colour. Unknown colours are ignored."""
    clean = _clean_map(mapping)
    root = parse(svg_bytes)
    if clean:
        _walk(root, clean)
    return etree.tostring(root, xml_declaration=True, encoding="utf-8")


def paint_by_id(svg_bytes: bytes, ids: set[str], inside: str, outside: str) -> bytes:
    """Recolour every coloured fill/stroke: `inside` on elements in `ids` (and
    their descendants), `outside` everywhere else. Used for render masks."""
    root = parse(svg_bytes)

    def paint(el, color):
        for prop in ("fill", "stroke"):
            val = el.get(prop)
            if val is not None and normalize(val):
                el.set(prop, color)
        style = el.get("style")
        if style:
            el.set("style", _CSS_DECL_RE.sub(
                lambda m: f"{m.group('prop')}:{color}" if normalize(m.group("val")) and
                m.group("prop").lower() in ("fill", "stroke") else m.group(0), style))

    def walk(el, inherited):
        if not isinstance(el.tag, str):
            return
        mine = inherited or el.get("id") in ids
        paint(el, inside if mine else outside)
        for child in el:
            walk(child, mine)

    walk(root, False)
    return etree.tostring(root, xml_declaration=True, encoding="utf-8")


def paint_by_color(svg_bytes: bytes, colors: dict[str, str], outside: str) -> bytes:
    """Recolour every coloured fill/stroke: colours in `colors` ({"#old": "#new"})
    get their new colour, every other colour gets `outside`. Used for render masks."""
    clean = {normalize(k): v for k, v in colors.items() if normalize(k)}
    root = parse(svg_bytes)

    def pick(val: str) -> str | None:
        norm = normalize(val)
        if not norm:
            return None
        return clean.get(norm, outside)

    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        for prop in ("fill", "stroke"):
            val = el.get(prop)
            if val is not None and pick(val):
                el.set(prop, pick(val))
        style = el.get("style")
        if style:
            el.set("style", _CSS_DECL_RE.sub(
                lambda m: f"{m.group('prop')}:{pick(m.group('val'))}"
                if m.group("prop").lower() in ("fill", "stroke") and pick(m.group("val")) else m.group(0),
                style))
        if etree.QName(el).localname == "style" and el.text:
            el.text = _CSS_DECL_RE.sub(
                lambda m: f"{m.group('prop')}:{pick(m.group('val'))}"
                if m.group("prop").lower() in ("fill", "stroke") and pick(m.group("val")) else m.group(0),
                el.text)
    return etree.tostring(root, xml_declaration=True, encoding="utf-8")


_SVG_NS = "{http://www.w3.org/2000/svg}"


def picture_size(data: bytes) -> tuple[float, float] | None:
    """For an SVG that holds a picture (an <image>, as Canva and "PNG to SVG"
    converters write), its drawing size (viewBox, else width/height; 1 x 1 when
    it has neither). None when it holds no picture or isn't readable SVG.
    Such a file has nothing for the stitch engine to sew; it is traced as a picture."""
    if b"<image" not in data:
        return None
    try:
        root = etree.fromstring(data, SAFE_PARSER)
    except etree.XMLSyntaxError:
        return None
    if root is None or root.tag not in (f"{_SVG_NS}svg", "svg"):
        return None
    if not any(True for _ in root.iter(f"{_SVG_NS}image", "image")):
        return None
    try:
        vb = [float(v) for v in re.split(r"[\s,]+", (root.get("viewBox") or "").strip()) if v]
    except ValueError:
        vb = []
    if len(vb) == 4 and vb[2] > 0 and vb[3] > 0:
        return vb[2], vb[3]
    try:
        w = float(re.sub(r"[a-z%]+$", "", (root.get("width") or "").strip(), flags=re.I))
        h = float(re.sub(r"[a-z%]+$", "", (root.get("height") or "").strip(), flags=re.I))
        if w > 0 and h > 0:
            return w, h
    except ValueError:
        pass
    return 1.0, 1.0
