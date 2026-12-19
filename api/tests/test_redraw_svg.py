"""Cleaning an AI redraw for embroidery, and the check that it matches the picture."""
from pathlib import Path

import pytest
from lxml import etree
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from svgelements import Path as SvgPath

from app.services.redraw_svg import (RedrawRejected, _hinted_font, agreement, clean_redraw,
                                     font_candidates, picture_box, thicken)

FONTS = Path(__file__).resolve().parents[2] / "fonts"
NS = {"s": "http://www.w3.org/2000/svg"}


def svg(body: str, defs: str = "") -> str:
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 1024 1024">'
            f'<defs>{defs}</defs><g id="background"><path fill="#ffffff" d="M0 256H1024V768H0Z"/></g>{body}</svg>')


def parsed(cleaned):
    return etree.fromstring(cleaned.svg)


def test_picture_box_is_the_fitted_centred_picture():
    assert picture_box(1024, 1024, 600, 300) == (0, 256, 1024, 512)
    assert picture_box(1024, 1024, 300, 600) == (256, 0, 512, 1024)


def test_canvas_is_cropped_to_the_picture():
    c = clean_redraw(svg('<circle cx="300" cy="512" r="100" fill="#c8102e"/>'), Image.new("RGB", (600, 300)), FONTS)
    root = parsed(c)
    assert root.get("viewBox") == "0 256 1024 512"
    assert (c.width, c.height) == (1024, 512)


def test_gradients_become_their_average_colour():
    defs = ('<linearGradient id="g"><stop offset="0" stop-color="#ff0000"/><stop offset="1" stop-color="#0000ff"/>'
            '</linearGradient><linearGradient id="near"><stop offset="0" stop-color="#1c3c60"/>'
            '<stop offset="1" stop-color="#1c3b5b"/></linearGradient>')
    c = clean_redraw(svg('<path fill="url(#g)" d="M100 300h200v200h-200z"/>'
                         '<circle cx="700" cy="512" r="90" style="fill:url(#near)"/>', defs),
                     Image.new("RGB", (600, 300)), FONTS)
    root = parsed(c)
    assert root.find(".//s:path[@d='M100 300h200v200h-200z']", NS).get("fill") == "#800080"
    assert "fill:#1c3c5e" in root.find(".//s:circle", NS).get("style")
    assert c.gradients_flattened == 2 and c.shaded is True
    assert c.colors == 3     # white backing, purple, navy


def test_two_nearly_equal_stops_are_not_reported_as_shading():
    defs = '<linearGradient id="g"><stop stop-color="#1c3c60"/><stop offset="1" stop-color="#1c3b5b"/></linearGradient>'
    c = clean_redraw(svg('<circle cx="500" cy="500" r="90" fill="url(#g)"/>', defs), Image.new("RGB", (600, 300)), FONTS)
    assert c.gradients_flattened == 1 and c.shaded is False


def test_shadows_faint_overlays_and_unsafe_elements_are_dropped():
    body = ('<g id="shadow"><path fill="#000" opacity="0.24" filter="url(#blur)" d="M100 300h300v300h-300z"/></g>'
            '<path id="keep" fill="#c8102e" d="M100 300h200v200h-200z"/>'
            '<path fill="#fff" opacity=".45" d="M100 300h200v20h-200z"/>'
            '<script>alert(1)</script><image href="https://example.com/x.png" width="10" height="10"/>'
            '<path id="handler" fill="#000080" onclick="x()" d="M500 300h100v100h-100z"/>'
            '<path id="remote" fill="url(https://example.com/paint.svg#g)" style="mask:url(//example.com/m)" '
            'd="M700 300h100v100h-100z"/>')
    c = clean_redraw(svg(body, '<filter id="blur"><feGaussianBlur stdDeviation="20"/></filter>'),
                     Image.new("RGB", (600, 300)), FONTS)
    root = parsed(c)
    text = c.svg.decode()
    assert root.find(".//s:path[@id='keep']", NS) is not None
    assert "filter" not in text and "script" not in text and "example.com" not in text and "onclick" not in text
    assert 'opacity=".45"' not in text
    assert c.dropped == 2     # the shadow and the highlight; script and image aren't artwork


def test_lettering_becomes_outlines_in_a_built_in_font():
    body = ('<path fill="#c8102e" d="M100 300h824v300h-824z"/>'
            '<g id="text" fill="#ffffff"><text x="512" y="480" text-anchor="middle" font-size="120" '
            'font-family="Impact, sans-serif" font-weight="900" textLength="600" '
            'lengthAdjust="spacingAndGlyphs">OAK &amp; IRON</text></g>')
    c = clean_redraw(svg(body), Image.new("RGB", (600, 300), "white"), FONTS)
    root = parsed(c)
    assert root.find(".//s:text", NS) is None
    outline = root.find(".//s:g[@id='text']/s:path", NS)
    assert outline.get("fill") == "#ffffff" and outline.get("d").startswith("M")
    # fitted to textLength, centred on x=512
    left, top, right, bottom = SvgPath(outline.get("d")).bbox()
    assert 212 <= left < 225 and 800 < right <= 812      # 600 wide, less the first and last side bearings
    assert 360 < top < 400 and 478 < bottom < 484        # capitals standing on the baseline y=480
    assert c.lettering == [{"text": "OAK & IRON", "font": "Anton-Regular", "match": 0.0, "recolored": False}]


def test_the_font_closest_to_the_customers_letters_wins_and_hidden_lettering_is_recoloured():
    # The customer's picture: orange script on green. The model called it a bold
    # serif and gave it the green of the backing, which would make the word vanish.
    picture = Image.new("RGB", (1024, 1024), "#14532d")
    font = ImageFont.truetype(str(FONTS / "files" / "Lobster-Regular.ttf"), 200)
    ImageDraw.Draw(picture).text((512, 512), "Daily", font=font, fill="#f59e0b", anchor="ms")
    width = font.getlength("Daily")
    body = ('<path fill="#14532d" d="M0 0H1024V1024H0Z"/>'
            f'<text x="512" y="512" text-anchor="middle" font-size="200" fill="#14532d" font-weight="bold" '
            f'font-family="Georgia, serif" textLength="{width:.0f}" lengthAdjust="spacingAndGlyphs">Daily</text>')
    c = clean_redraw(svg(body), picture.filter(ImageFilter.GaussianBlur(2)), FONTS)
    (entry,) = c.lettering
    assert entry["font"] == "Lobster-Regular" and entry["match"] > 0.6 and entry["recolored"] is True
    fill = parsed(c).findall(".//s:path", NS)[-1].get("fill")
    r, g, b = (int(fill[i:i + 2], 16) for i in (1, 3, 5))
    assert r > 200 and 120 < g < 190 and b < 80          # orange again


def test_lettering_on_a_curve_follows_the_curve():
    defs = '<path id="arc" d="M164 512A348 348 0 0 1 860 512"/>'
    body = ('<circle cx="512" cy="512" r="440" fill="#fcf6e2"/>'
            '<text font-size="74" fill="#195b3b" text-anchor="middle" font-family="Arial, sans-serif">'
            '<textPath href="#arc" startOffset="50%" textLength="700" lengthAdjust="spacingAndGlyphs">'
            'RIVERSIDE ROASTERS</textPath></text>')
    c = clean_redraw(svg(body, defs), Image.new("RGB", (500, 500), "white"), FONTS)
    d = parsed(c).findall(".//s:path", NS)[-1].get("d")
    left, top, right, bottom = SvgPath(d).bbox()
    # the letters ride the half circle (centre 512,512, radius 348): up to its top, down both sides
    assert 100 < top < 170 and bottom < 520
    assert left < 300 and right > 724 and abs((left + right) / 2 - 512) < 15
    assert c.lettering[0]["text"] == "RIVERSIDE ROASTERS"


@pytest.mark.parametrize("body, why", [
    ('<text x="10" y="500" rotate="10 20 30" font-size="40">ABC</text>', "rotated"),
    ('<text x="10" y="500" font-size="40"><textPath href="#missing">ABC</textPath></text>', "curve"),
    ('<text x="10" y="500" font-size="40">日本語</text>', "font"),
])
def test_lettering_that_cannot_be_rebuilt_rejects_the_redraw(body, why):
    with pytest.raises(RedrawRejected, match=why):
        clean_redraw(svg('<path fill="#c8102e" d="M0 300h100v100h-100z"/>' + body), Image.new("RGB", (600, 300)), FONTS)


@pytest.mark.parametrize("text", ["<svg", "<html><body/></html>",
                                  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9"><defs><path d="M0 0h9"/></defs></svg>'])
def test_broken_or_empty_redraws_are_rejected(text):
    with pytest.raises(RedrawRejected):
        clean_redraw(text, Image.new("RGB", (600, 300)), FONTS)


def test_entities_are_not_expanded():
    bomb = ('<?xml version="1.0"?><!DOCTYPE svg [<!ENTITY x SYSTEM "file:///etc/passwd">]>'
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024"><path fill="#c8102e" d="M0 0h9v9z"/>'
            '<desc>&x;</desc></svg>')
    c = clean_redraw(bomb, Image.new("RGB", (100, 100)), FONTS)
    assert b"root:" not in c.svg


def test_font_kind_follows_the_family_the_model_named():
    fonts = font_candidates(FONTS)
    assert _hinted_font("Impact, 'Arial Narrow', sans-serif", "900", fonts)[0].stem == "Anton-Regular"
    assert _hinted_font("'Brush Script MT', cursive", "400", fonts)[0].stem.startswith("DancingScript")
    assert _hinted_font("Rockwell, serif", "bold", fonts)[0].stem == "AlfaSlabOne-Regular"
    assert len(_hinted_font("Nothing Known", "400", fonts)) == len(fonts)


# ---- the safety check ------------------------------------------------------
def logo(bar_box=(360, 130, 480, 180), ear="#d4a853", shadow=False) -> Image.Image:
    im = Image.new("RGB", (600, 300), "white")
    d = ImageDraw.Draw(im)
    if shadow:
        soft = Image.new("L", im.size, 0)
        ImageDraw.Draw(soft).ellipse([50, 50, 270, 270], fill=90)
        im.paste(Image.new("RGB", im.size, "#444444"), (0, 0), soft.filter(ImageFilter.GaussianBlur(10)))
        d = ImageDraw.Draw(im)
    d.ellipse([30, 30, 250, 250], fill="#c8102e")
    d.rectangle([320, 60, 560, 240], fill="#1f3a5f")
    d.rectangle(bar_box, fill="#ffc800")
    d.polygon([(520, 60), (560, 60), (560, 110)], fill=ear)
    return im

# ---- the copy the stitch engine opens ---------------------------------------
def sewing(cleaned):
    return etree.fromstring(cleaned.sewing_svg)


def shapes(cleaned):
    return [(p.get("id"), p.get("fill")) for p in sewing(cleaned).findall("s:path", NS)]


def test_the_page_is_left_out_and_its_colour_is_the_fabric():
    body = '<path fill="#1c3c5e" d="M100 300h300v300h-300z"/>'
    cream_page = svg(body).replace('fill="#ffffff"', 'fill="#f1efe2"')
    c = clean_redraw(cream_page, Image.new("RGB", (600, 300)), FONTS)
    assert c.fabric == "#f1efe2" and shapes(c) == [("redraw-2", "#1c3c5e")]
    assert sewing(c).get("viewBox") == "0 0 1024 512"
    # the checked drawing still has its page, so the match with the customer's picture is judged as before
    assert len(parsed(c).findall(".//s:path", NS)) == 2


def test_a_drawing_without_a_page_sits_on_white():
    raw = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">'
           '<path fill="#1c3c5e" d="M100 300h300v300h-300z"/></svg>')
    c = clean_redraw(raw, Image.new("RGB", (600, 300)), FONTS)
    assert c.fabric == "#ffffff" and shapes(c) == [("redraw-1", "#1c3c5e")]


def test_shapes_in_the_page_colour_become_holes_in_what_lies_under_them():
    # a badge: dark disc, a band in the page's colour, a smaller dark disc
    body = ('<circle cx="512" cy="512" r="200" fill="#1c3c5e"/><circle cx="512" cy="512" r="170" fill="#fefefe"/>'
            '<circle cx="512" cy="512" r="150" fill="#1c3c5e"/>')
    c = clean_redraw(svg(body), Image.new("RGB", (600, 300)), FONTS)
    assert shapes(c) == [("redraw-2", "#1c3c5e"), ("redraw-4", "#1c3c5e")]
    ring = sewing(c).find("s:path[@id='redraw-2']", NS)
    assert ring.get("fill-rule") == "evenodd"
    left, top, right, bottom = SvgPath(ring.get("d")).bbox()
    assert (round(left), round(right)) == (312, 712)                       # still the full disc outside
    assert abs(SvgPath(ring.get("d")).length(error=1e-3) - 2 * 3.14159 * (200 + 170)) < 5   # outer edge + the hole's


def test_rebuilt_lettering_sews_even_in_the_page_colour():
    body = ('<path fill="#c8102e" d="M100 300h824v300h-824z"/>'
            '<text x="512" y="480" text-anchor="middle" font-size="120" fill="#ffffff" '
            'font-family="Impact, sans-serif">OAK</text>')
    c = clean_redraw(svg(body), Image.new("RGB", (600, 300), "white"), FONTS)
    letters = ["redraw-lettering-1-1", "redraw-lettering-1-2", "redraw-lettering-1-3"]
    assert c.lettering_ids == letters
    assert shapes(c) == [("redraw-2", "#c8102e")] + [(letter, "#ffffff") for letter in letters]
    block = sewing(c).find("s:path[@id='redraw-2']", NS)
    assert len(list(SvgPath(block.get("d")).as_subpaths())) == 1    # nothing cut out of the block under the letters


def test_each_letter_is_its_own_shape_so_the_thread_is_cut_between_letters():
    # One shape for the whole line sewed in one go: thread ran from letter to letter (2026-12-19).
    body = ('<text x="512" y="480" text-anchor="middle" font-size="120" fill="#1c3c5e" '
            'font-family="Impact, sans-serif">Oi</text>')
    c = clean_redraw(svg(body), Image.new("RGB", (600, 300), "white"), FONTS)
    pieces = sewing(c).findall("s:path", NS)
    assert [p.get("id") for p in pieces] == ["redraw-lettering-1-1", "redraw-lettering-1-2", "redraw-lettering-1-3"]
    assert c.lines[0].id == "redraw-lettering-1" and c.lines[0].ids == [p.get("id") for p in pieces]
    outlines = sorted(len(list(SvgPath(p.get("d")).as_subpaths())) for p in pieces)
    assert outlines == [1, 1, 2]                      # the i's stem, its dot, and the O with its hole
    boxes = [SvgPath(p.get("d")).bbox() for p in pieces]
    assert boxes[0][2] < min(b[0] for b in boxes[1:])   # the O ends before the i begins


def test_thin_lettering_can_be_thickened_evenly(tmp_path):
    p = tmp_path / "d.svg"
    p.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" viewBox="0 0 100 100">'
                 '<path id="a" fill="#000" d="M10 10h2v40h-2z"/><path id="b" fill="#000" d="M30 10h2v40h-2z"/></svg>')
    assert thicken(p, ["a"], 0.5) == ["a"]
    paths = {e.get("id"): e for e in etree.parse(str(p)).getroot().findall("s:path", NS)}
    left, top, right, bottom = SvgPath(paths["a"].get("d")).bbox()
    assert (round(left, 1), round(right, 1), round(top, 1), round(bottom, 1)) == (9.5, 12.5, 9.5, 50.5)
    assert paths["b"].get("d") == "M30 10h2v40h-2z"


def test_every_shape_is_one_path_in_the_pictures_own_coordinates():
    body = ('<g transform="translate(100 256)"><rect x="0" y="100" width="200" height="50" fill="#c8102e"/>'
            '<ellipse cx="400" cy="200" rx="80" ry="40" fill="#195b3b"/>'
            '<polygon points="600,100 700,100 650,200" fill="#d79d1f"/></g>')
    c = clean_redraw(svg(body), Image.new("RGB", (600, 300)), FONTS)
    root = sewing(c)
    assert [etree.QName(el).localname for el in root] == ["path", "path", "path"]
    assert all(el.get("transform") is None for el in root)
    boxes = [tuple(round(v) for v in SvgPath(el.get("d")).bbox()) for el in root]
    # the group's shift and the crop to the picture (256 down) are both in the numbers
    assert boxes == [(100, 100, 300, 150), (420, 160, 580, 240), (700, 100, 800, 200)]


def test_hairline_outlines_are_dropped_and_real_ones_kept():
    body = ('<path fill="#fff9d8" stroke="#8b6b2c" stroke-width="2" d="M100 300h300v300h-300z"/>'
            '<path fill="none" stroke="#8b6b2c" stroke-width="2" d="M500 300h300"/>'
            '<path fill="none" stroke="#195b3b" stroke-width="12" d="M500 500h300"/>')
    c = clean_redraw(svg(body), Image.new("RGB", (600, 300)), FONTS)
    kept = {p.get("id"): (p.get("fill"), p.get("stroke"), p.get("stroke-width")) for p in sewing(c)}
    assert kept == {"redraw-2": ("#fff9d8", None, None), "redraw-4": ("none", "#195b3b", "12")}


def test_a_drawing_that_is_only_page_colour_is_rejected():
    with pytest.raises(RedrawRejected, match="nothing left to sew"):
        clean_redraw(svg('<circle cx="512" cy="512" r="100" fill="#fdfdfd"/>'), Image.new("RGB", (600, 300)), FONTS)




def test_a_faithful_redraw_matches_everywhere():
    noisy = logo().resize((300, 150)).resize((600, 300)).filter(ImageFilter.GaussianBlur(1))
    match, worst = agreement(noisy, logo().resize((1024, 512)))
    assert match > 0.98 and worst < 0.1


def test_a_dropped_soft_shadow_still_matches():
    match, worst = agreement(logo(shadow=True), logo())
    assert match > 0.98 and worst < 0.1


def test_a_moved_part_shows_in_the_worst_patch_not_the_overall_share():
    match, worst = agreement(logo(), logo(bar_box=(360, 190, 480, 215)))
    assert match > 0.9          # the overall share alone would wave it through
    assert worst > 0.5


def test_a_recoloured_part_shows_in_the_worst_patch():
    _, worst = agreement(logo(), logo(ear="#1f3a5f"))
    assert worst > 0.25


def test_a_different_picture_does_not_match():
    other = Image.new("RGB", (600, 300), "#14532d")
    match, worst = agreement(logo(), other)
    assert match < 0.6 and worst == 1.0
