"""Make the raised parts of a 3D puff preview look raised.

The engine's realistic render is lit flat, so puff columns look the same as
flat satin. Given a mask of the puff parts (a second render of the same design
with puff elements in white and everything else in black, so both images share
one crop), this adds what the eye reads as height: a soft shadow cast down and
to the right on the fabric and flat stitching, a highlight along the top-left
edges, and shade along the bottom-right edges of each raised shape.
"""
from __future__ import annotations

import io

import numpy as np
from PIL import Image, ImageFilter


def mask_from_render(png_bytes: bytes, size: tuple[int, int]) -> Image.Image | None:
    """Puff mask (L, 0-255) from the white-on-black render, or None if it doesn't line up."""
    m = Image.open(io.BytesIO(png_bytes)).convert("L")
    if m.size != size:
        return None
    # Thread sheen makes the white puff thread render as streaky grey, and the
    # black flat thread catches a little light. Keep only clearly white pixels,
    # then close the gaps between stitch rows (dilate, then erode) so each
    # puff column becomes one solid shape.
    solid = m.point(lambda v: 255 if v > 110 else 0)
    closed = solid.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(9))
    closed = closed.filter(ImageFilter.MinFilter(3))  # pull back off the outline
    return closed.filter(ImageFilter.GaussianBlur(1.0))


def add_puff_relief(image_png: bytes, mask: Image.Image, px_per_mm: float) -> bytes:
    img = Image.open(io.BytesIO(image_png)).convert("RGB")
    a = np.asarray(img).astype(np.float32) / 255.0
    m = np.asarray(mask).astype(np.float32) / 255.0  # 1 inside puff

    # Cast shadow: the mask moved down-right by ~0.6 mm and blurred, only where
    # it falls outside the raised part.
    shift = max(3, int(round(0.9 * px_per_mm)))
    shadow_img = Image.fromarray((m * 255).astype(np.uint8)).transform(
        mask.size, Image.AFFINE, (1, 0, -shift, 0, 1, -shift), fillcolor=0)
    shadow = np.asarray(shadow_img.filter(ImageFilter.GaussianBlur(shift * 0.6))).astype(np.float32) / 255.0
    shadow *= (1 - m)
    a *= (1 - 0.6 * shadow)[..., None]

    # Edge lighting inside the raised part: light from the top left.
    soft = np.asarray(mask.filter(ImageFilter.GaussianBlur(max(1.5, 0.5 * px_per_mm)))).astype(np.float32) / 255.0
    gy, gx = np.gradient(soft)
    # Light comes from the top left, the same side the shadow falls away from.
    # The mask rises from 0 to 1 going into the shape across its top and left
    # edges, so the gradient is positive there: those edges catch the light,
    # and the bottom and right edges (negative gradient) fall into shade.
    light = gx + gy
    light = np.clip(light * (4.0 * px_per_mm / 8), -1, 1) * m
    a = np.where(light[..., None] > 0,
                 a + (1 - a) * 0.65 * light[..., None],
                 a * (1 + 0.6 * light[..., None]))
    # A little lift on the whole raised surface.
    a = a + (1 - a) * 0.08 * m[..., None]

    out = io.BytesIO()
    Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).save(out, format="PNG")
    return out.getvalue()
