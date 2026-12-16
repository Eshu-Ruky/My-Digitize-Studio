"""Keep white and other very light thread its real colour in the preview.

The engine (Ink/Stitch lib/threads/color.py, `ThreadColor.visible_on_white`)
draws every thread lighter than HLS lightness 0.85 at 0.85, keeping hue and
HLS saturation, so it shows up on a white page. Near-white thread has a high
HLS saturation (white #F8FAFC is 0.4), so the cap turns it into a clear tint:
#F8FAFC is drawn as pale blue #C9D8E8. The realistic render darkens it once
more. The stitch files are not affected; they carry the real colour.

Two fixes here:
- `true_stop_colors` maps the colour stops `preview stats` reads off the
  engine's drawing back to the design's real thread colours.
- `restore_light_threads` repaints the light threads in the realistic
  preview. A second render of the same design, with each light colour painted
  in a pure marker (red, green, blue) and everything else black on black
  fabric, shares the preview's crop and says where each light thread sits.
  Those pixels keep their shading (stitch texture, sheen) but take the real
  colour, at the brightness the engine gives other threads, with highlights
  held at 240/255 like the puff shading (Ruky: no blown-out pale thread).
"""
from __future__ import annotations

import colorsys
import io

import numpy as np
from PIL import Image, ImageFilter

ENGINE_LIGHTNESS_CAP = 0.85    # visible_on_white
MARKERS = ("#ff0000", "#00ff00", "#0000ff")  # one light colour per channel of the marker render
HIGHLIGHT_CEILING = 240        # brightest a repainted channel may get
SHADE_CONTRAST = 0.5           # power on the render's shading inside a light thread
HIGHLIGHT_PERCENTILE = 97     # share of a light thread's pixels kept under the ceiling
# Median brightness of a thread in the engine's realistic render, as a share of
# the thread colour's own (measured on the gold and navy of the wolf sample:
# 0.96 and 1.2; the lower one, so light thread isn't pushed into the ceiling).
RENDER_TONE = 0.96
_LUMA = np.array([0.299, 0.587, 0.114])


def _rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _hex(rgb) -> str:
    return "#" + "".join(f"{int(v):02X}" for v in rgb)


def is_light(hex_color: str) -> bool:
    """True for a thread the engine draws in a different colour than it sews."""
    r, g, b = _rgb(hex_color)
    return colorsys.rgb_to_hls(r / 255, g / 255, b / 255)[1] > ENGINE_LIGHTNESS_CAP


def engine_display_color(hex_color: str) -> str:
    """The colour the engine draws a thread in (`visible_on_white`, values truncated like its hex)."""
    r, g, b = _rgb(hex_color)
    h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    shown = colorsys.hls_to_rgb(h, min(l, ENGINE_LIGHTNESS_CAP), s)
    return _hex(v * 255 for v in shown)


def true_stop_colors(stop_colors: list[str], design_colors: list[str]) -> list[str]:
    """Map each engine-drawn stop colour back to the design colour it came from.

    Exact match on the engine's own conversion first; failing that, the
    nearest design colour as the engine draws it (within a few levels, for
    rounding), else the stop colour as it was.
    """
    designs = [c.upper() for c in design_colors if c]
    shown = {d: _rgb(engine_display_color(d)) for d in designs}
    out = []
    for stop in stop_colors:
        if not stop or not designs:
            out.append(stop)
            continue
        s = _rgb(stop)
        best = min(designs, key=lambda d: sum((a - b) ** 2 for a, b in zip(shown[d], s)))
        far = max(abs(a - b) for a, b in zip(shown[best], s))
        out.append(best if far <= 3 else stop.upper())
    return out


def marker_mask(render_png: bytes, channel: int, size: tuple[int, int]) -> Image.Image | None:
    """Where the light thread painted in MARKERS[channel] lies (L, 0-255), or None if the crops differ."""
    m = Image.open(io.BytesIO(render_png)).convert("RGB")
    if m.size != size:
        return None
    a = np.asarray(m).astype(np.int16)
    others = np.delete(a, channel, axis=2).max(axis=2)
    pure = np.clip(a[..., channel] - others, 0, 255).astype(np.uint8)
    # Marker thread on black fabric renders streaky (sheen, gaps between rows).
    # Keep clearly marked pixels, then close the gaps between stitch rows so
    # the thread reads as one shape; a small close keeps thin dark details
    # sewn on top of it (eye dots, outlines) out of the mask.
    pad = 8
    solid = Image.new("L", (m.width + 2 * pad, m.height + 2 * pad), 0)
    solid.paste(Image.fromarray(pure).point(lambda v: 255 if v > 50 else 0), (pad, pad))
    closed = solid.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5))
    closed = closed.crop((pad, pad, pad + m.width, pad + m.height))
    return closed.filter(ImageFilter.GaussianBlur(0.8))


def restore_light_threads(preview_png: bytes, masks: list[tuple[str, Image.Image]]) -> bytes:
    """Repaint each (true colour, mask) region of the realistic preview in the true colour."""
    im = Image.open(io.BytesIO(preview_png))
    alpha = im.getchannel("A") if im.mode in ("RGBA", "LA") else None
    a = np.asarray(im.convert("RGB")).astype(np.float32)
    luma = a @ _LUMA
    for color, mask in masks:
        m = np.asarray(mask).astype(np.float32) / 255.0
        inside = m > 0.5
        if not inside.any():
            continue
        # shading relative to this thread's typical brightness in the render
        # Gentler than the render's own: white thread full of deep streaks reads as grey.
        shade = (luma / max(float(np.median(luma[inside])), 1.0)) ** SHADE_CONTRAST
        true = np.array(_rgb(color), dtype=np.float32)
        # White at the render's usual tone would sit on the ceiling and lose its
        # sheen: scale it down so only the brightest few percent reach 240.
        top = float(np.percentile(shade[inside], HIGHLIGHT_PERCENTILE)) * max(float(true.max()), 1.0)
        tone = min(RENDER_TONE, HIGHLIGHT_CEILING / max(top, 1.0))
        repainted = np.minimum(true[None, None, :] * (tone * shade)[..., None], HIGHLIGHT_CEILING)
        a = a * (1 - m[..., None]) + repainted * m[..., None]
    out = Image.fromarray(np.clip(a, 0, 255).round().astype(np.uint8), "RGB")
    if alpha is not None:
        out.putalpha(alpha)
    buf = io.BytesIO()
    out.save(buf, format="PNG")
    return buf.getvalue()
