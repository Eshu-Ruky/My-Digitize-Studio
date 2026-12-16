import io

import numpy as np
from PIL import Image

from app.services.light_thread import (HIGHLIGHT_CEILING, MARKERS, engine_display_color, is_light,
                                       marker_mask, restore_light_threads, true_stop_colors)


def test_engine_draws_near_white_as_pale_blue():
    # what the wolf sample showed: white #F8FAFC came back as #C9D8E8
    assert engine_display_color("#F8FAFC") == "#C9D8E8"
    assert engine_display_color("#1B2A4A") == "#1B294A"  # the engine truncates, as seen in the wolf run
    assert is_light("#F8FAFC") and is_light("#ffffff")
    assert not is_light("#D4A853") and not is_light("#C9D8E8")


def test_stop_colours_map_back_to_design_colours():
    design = ["#d4a853", "#1b2a4a", "#f8fafc"]
    stops = ["#D4A852", "#1B294A", "#C9D8E8", "#123456"]
    assert true_stop_colors(stops, design) == ["#D4A853", "#1B2A4A", "#F8FAFC", "#123456"]
    assert true_stop_colors(["#D9D9D9"], ["#ffffff"]) == ["#FFFFFF"]
    assert true_stop_colors(["#C9D8E8"], []) == ["#C9D8E8"]


def _png(im):
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def test_marker_mask_finds_its_channel_only():
    render = Image.new("RGB", (60, 40), (0, 0, 0))
    render.paste((190, 0, 0), (0, 0, 30, 40))      # red marker thread
    render.paste((120, 120, 120), (30, 0, 60, 40))  # black thread catching light: grey, not a marker
    red = np.asarray(marker_mask(_png(render), MARKERS.index("#ff0000"), (60, 40)))
    assert red[20, 10] > 200 and red[20, 50] < 20
    assert marker_mask(_png(render), 0, (61, 40)) is None


def test_restore_paints_white_without_blowing_out():
    rng = np.random.default_rng(0)
    pale = np.array([160, 197, 224], dtype=np.float32)
    shade = rng.uniform(0.6, 1.4, size=(40, 60, 1)).astype(np.float32)
    px = np.clip(pale * shade, 0, 255).astype(np.uint8)
    preview = Image.fromarray(px, "RGB").convert("RGBA")
    mask = Image.new("L", (60, 40), 0)
    mask.paste(255, (0, 0, 30, 40))
    out = np.asarray(Image.open(io.BytesIO(restore_light_threads(_png(preview), [("#F8FAFC", mask)]))))
    left, right = out[:, :30, :3].astype(int), out[:, 30:, :3]
    assert left.max() <= HIGHLIGHT_CEILING
    assert abs(left[..., 2] - left[..., 0]).mean() < 8   # neutral white, not blue
    assert np.median(left) > 190
    assert (right == px[:, 30:]).all()                   # other threads untouched
    assert out.shape[2] == 4                              # alpha kept
