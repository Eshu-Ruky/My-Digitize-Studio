"""Tiled diagonal watermark for the public stitch preview."""
from __future__ import annotations

import io
import math

from PIL import Image, ImageDraw, ImageFont

MAX_SIDE_PX = 1600


def _font(size: int) -> ImageFont.ImageFont:
    for name in ("DejaVuSans-Bold.ttf", "Arial Bold.ttf", "LiberationSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def watermark_png(png_bytes: bytes, text: str, *, background: str = "#ffffff",
                  opacity: int = 46, angle_deg: float = 30.0) -> bytes:
    """Flatten the preview onto `background`, then tile `text` across it at an angle.

    The tiles cover the whole image (a rotated layer as large as the image's
    diagonal, cropped to the centre), so no corner is left clean enough to
    crop out.
    """
    src = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    if max(src.size) > MAX_SIDE_PX:
        src.thumbnail((MAX_SIDE_PX, MAX_SIDE_PX), Image.LANCZOS)
    w, h = src.size

    base = Image.new("RGBA", src.size, background)
    base.alpha_composite(src)

    diag = int(math.hypot(w, h)) + 2
    layer = Image.new("RGBA", (diag, diag), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    size = max(14, min(w, h) // 18)
    font = _font(size)
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    tw, th = right - left, bottom - top
    # sparse enough to see the stitching between marks, dense enough to cover it
    step_x, step_y = tw + size * 3, th + size * 4
    for row, y in enumerate(range(0, diag, step_y)):
        offset = (step_x // 2) if row % 2 else 0
        for x in range(-step_x, diag, step_x):
            draw.text((x + offset, y), text, font=font, fill=(255, 255, 255, opacity + 40),
                      stroke_width=max(1, size // 24), stroke_fill=(40, 40, 40, opacity))

    layer = layer.rotate(angle_deg, resample=Image.BICUBIC)
    x0, y0 = (diag - w) // 2, (diag - h) // 2
    base.alpha_composite(layer.crop((x0, y0, x0 + w, y0 + h)))

    out = io.BytesIO()
    base.convert("RGB").save(out, format="PNG")
    return out.getvalue()
