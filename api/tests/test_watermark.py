import io

from PIL import Image

from app.services.watermark import watermark_png


def _png(size, color=(0, 0, 0, 0)):
    buf = io.BytesIO()
    Image.new("RGBA", size, color).save(buf, format="PNG")
    return buf.getvalue()


def test_watermark_covers_every_corner():
    out = Image.open(io.BytesIO(watermark_png(_png((800, 500)), "PREVIEW · BRAND"))).convert("RGB")
    assert out.size == (800, 500)
    # transparent input flattened onto white, then marked: each quadrant has marks
    for (x0, y0) in [(0, 0), (400, 0), (0, 250), (400, 250)]:
        quad = out.crop((x0, y0, x0 + 400, y0 + 250))
        assert quad.getextrema()[0][0] < 240, f"no watermark in quadrant {(x0, y0)}"


def test_large_previews_are_downscaled():
    out = Image.open(io.BytesIO(watermark_png(_png((4000, 1000), (255, 0, 0, 255)), "X")))
    assert max(out.size) == 1600
