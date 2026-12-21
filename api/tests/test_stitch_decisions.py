"""The digitizer's decisions (services/stitch_decisions.py) on the sample artwork."""
from pathlib import Path

from lxml import etree

from app.services import stitch_decisions as sd

SAMPLES = Path(__file__).resolve().parents[1] / "scripts" / "samples"


def plan_of(name: str) -> sd.Plan:
    return sd.plan_design(SAMPLES / name)


def by_id(plan: sd.Plan) -> dict[str, sd.Shape]:
    return {s.id: s for s in plan.shapes}


def test_silhouette_under_a_face_is_a_border_sewn_after_it():
    shapes = by_id(plan_of("wolf.svg"))
    outline = shapes["outline"]
    assert outline.role == "border"
    # only the rim is left, and it runs a little under the head
    assert outline.border_geom.area < 0.4 * outline.geom.area
    assert outline.border_geom.intersection(shapes["head"].geom).area > 0
    assert outline.after in {"head", "ear-l", "ear-r"}
    assert shapes["head"].role == "fill"


def test_mirror_pairs_get_mirrored_angles():
    angles = plan_of("wolf.svg").angles
    for left, right in (("ear-l", "ear-r"), ("cheek-l", "cheek-r"), ("eye-l", "eye-r")):
        assert abs((angles[left] + angles[right]) % 180) < 0.2, (left, angles[left], angles[right])
        assert sd._gap(angles[left], angles[right]) > 10


def test_face_of_a_mirrored_design_sews_as_two_mirrored_halves():
    plan = plan_of("wolf.svg")
    head = by_id(plan)["head"]
    assert head.split_x is not None
    assert abs((plan.angles["head"] + plan.angles["head" + sd.RIGHT_HALF]) % 180) < 0.2


LOGO = (b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 756 453">'
        b'<rect id="bg" x="38" y="38" width="680" height="378" rx="45" fill="#c8102e"/>'
        b'<circle id="disc" cx="378" cy="227" r="132" fill="#1f3a5f"/>'
        b'<path id="bar" d="M227 378 L529 378" stroke="#ffffff" stroke-width="12"/>'
        b'<path id="hair" d="M227 400 L529 400" stroke="#ffffff" stroke-width="1.5"/></svg>')


def test_touching_fills_never_share_a_direction():
    plans = [plan_of(name) for name in ("wolf.svg", "bear.svg", "crest.svg")] + [sd.plan_design_bytes(LOGO)]
    for plan in plans:
        fills = [s for s in plan.shapes if s.role == "fill" and s.split_x is None]
        assert len(set(plan.angles.values())) > 1
        for a in fills:
            for b in fills:
                if a.order < b.order and a.visible.distance(b.visible) < sd.TOUCH_MM:
                    # 30 degrees is the aim; where three fills meet, the best left is kept
                    assert sd._gap(a.angle, b.angle) >= 20, (a.id, b.id, a.angle, b.angle)


def test_a_line_with_body_is_a_satin_and_only_the_stacked_fill_is_redrawn():
    plan = sd.plan_design_bytes(LOGO)   # background, disc, a 3.2 mm bar and a 0.4 mm hairline
    assert [s.role for s in plan.shapes] == ["fill", "fill", "line", "line"]
    assert plan.thick_lines == ["bar"]
    assert by_id(plan)["bg"].angle == sd.BACKGROUND_ANGLE
    out, changed = sd.restructure(LOGO, plan)
    assert changed == ["bg"]            # cut away under the disc; nothing else moves
    ids = [el.get("id") for el in etree.fromstring(out).iter() if isinstance(el.tag, str) and el.get("id")]
    assert ids == ["bg", "disc", "bar", "hair"]


def test_a_fill_is_cut_away_under_a_fill_sewn_over_it_keeping_an_overlap():
    plan = sd.plan_design_bytes(LOGO)
    bg, disc = by_id(plan)["bg"], by_id(plan)["disc"]
    assert bg.cut_under == ["disc"]
    # the disc's middle is gone from the background ...
    assert bg.cut_geom.intersection(disc.geom.buffer(-1.5)).area < 0.5
    # ... but a 1 mm band stays under the disc's edge, so pull can't open a gap
    band = bg.cut_geom.intersection(disc.geom).area
    assert abs(band - disc.geom.length * sd.CUT_OVERLAP_MM) < 0.15 * band
    # the bar sews as a satin on the unbroken background (D9): no hole under it
    bar = by_id(plan)["bar"]
    assert bg.cut_geom.intersection(bar.geom).area > 0.95 * bar.geom.area
    # the redrawn file reads back with the hole
    again = by_id(sd.plan_design_bytes(sd.restructure(LOGO, plan)[0]))
    assert abs(again["bg"].geom.area - bg.cut_geom.area) < 0.02 * bg.cut_geom.area


def _svg(*shapes: str) -> bytes:
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 300">' + "".join(shapes) + "</svg>").encode()


BG = '<rect id="bg" x="0" y="0" width="400" height="300" fill="#1f3a5f"/>'


def test_satins_small_shapes_and_cuts_that_split_a_fill_cut_nothing():
    # a satin-wide bar (5 mm) and a 4 mm square sit on the background
    plan = sd.plan_design_bytes(_svg(BG, '<rect id="bar" x="40" y="40" width="300" height="19" fill="#fff"/>',
                                     '<rect id="dot" x="200" y="200" width="15" height="15" fill="#fff"/>'))
    assert by_id(plan)["bar"].satin
    assert by_id(plan)["bg"].cut_geom is None
    # a band right across the background would cut it in two: left whole
    plan = sd.plan_design_bytes(_svg(BG, '<rect id="band" x="-5" y="100" width="410" height="80" fill="#fff"/>'))
    assert by_id(plan)["bg"].cut_geom is None


def test_puff_limits_count_wider_shapes_as_satins():
    svg = _svg(BG, '<rect id="block" x="100" y="100" width="150" height="38" fill="#fff"/>')   # 10 mm tall
    assert by_id(sd.plan_design_bytes(svg))["bg"].cut_under == ["block"]
    assert by_id(sd.plan_design_bytes(svg, (12.0, 20.0)))["bg"].cut_geom is None


LETTERS = "".join(f'<rect id="l{i}" x="{60 + 60 * i}" y="120" width="26" height="30" fill="#fff"/>' for i in range(4))


def test_a_fill_under_lettering_turns_its_rows_away_from_the_letters_stitches():
    # Upright letters: level stitches in the stems, upright ones in the bars.
    # The background's usual 20 degrees is too close to level (L23).
    plan = sd.plan_design_bytes(_svg(BG, LETTERS))
    bg = by_id(plan)["bg"]
    assert set(bg.satins_on_top) == {"l0", "l1", "l2", "l3"}
    assert sd._gap(bg.angle, 0) >= sd.MIN_NEIGHBOUR_DEGREES
    assert sd._gap(bg.angle, 90) >= sd.MIN_NEIGHBOUR_DEGREES
    # one compact satin is not lettering: its stitches could run any way
    plan = sd.plan_design_bytes(_svg(BG, '<rect id="l0" x="60" y="120" width="26" height="30" fill="#fff"/>'))
    assert by_id(plan)["bg"].angle == sd.BACKGROUND_ANGLE


def test_a_long_satin_on_a_fill_keeps_the_rows_clear_of_its_stitches():
    # a level bar 4 mm tall: its satin stitches stand upright (90 degrees)
    plan = sd.plan_design_bytes(_svg(BG, '<rect id="bar" x="40" y="140" width="300" height="15" fill="#fff"/>',
                                     '<rect id="up" x="200" y="20" width="15" height="100" fill="#fff"/>'))
    bg = by_id(plan)["bg"]
    assert bg.satins_on_top == ["bar", "up"]
    for stitch in (90.0, 0.0):
        assert sd._gap(bg.angle, stitch) >= sd.MIN_NEIGHBOUR_DEGREES
    # a satin lying on another shape, not on the fill, doesn't count (a pupil on an eye)
    plan = sd.plan_design_bytes(_svg(BG, '<rect id="eye" x="100" y="100" width="150" height="100" fill="#eee"/>',
                                     '<rect id="pupil" x="120" y="140" width="110" height="15" fill="#000"/>'))
    assert by_id(plan)["bg"].satins_on_top == []
    assert by_id(plan)["eye"].satins_on_top == ["pupil"]


def test_restructure_redraws_the_border_and_moves_it_after_its_fill():
    plan = plan_of("bear.svg")
    out, changed = sd.restructure((SAMPLES / "bear.svg").read_bytes(), plan)
    assert "outline" in changed and "face" in changed   # border redrawn, face cut in two
    ids = [el.get("id") for el in etree.fromstring(out).iter() if isinstance(el.tag, str) and el.get("id")]
    assert ids.index("outline") > ids.index("face" + sd.RIGHT_HALF)
    assert ids.index("face") < ids.index("face" + sd.RIGHT_HALF) < ids.index("muzzle")
    # the redrawn file reads back as the plan said: a thin rim, not a silhouette
    again = by_id(sd.plan_design_bytes(out))
    mean, _ = sd.widths(again["outline"].geom)
    assert mean < sd.BORDER_MEAN_MAX_MM


def test_a_document_in_other_units_is_left_alone():
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="100mm" viewBox="0 0 100 100">' \
          b'<rect id="a" width="100" height="100" fill="#111"/><rect id="b" x="8" y="8" width="84" height="84" fill="#eee"/></svg>'
    plan = sd.plan_design_bytes(svg)
    assert sd.restructure(svg, plan) == (svg, [])


def test_a_fill_turns_so_its_rows_are_not_broken_into_sections():
    # An L: level or upright rows cross it in one piece each; rows running
    # down to the right leave the upright and come back into the foot.
    ell = sd.plan_design_bytes(_svg('<path id="L" d="M0 0 L60 0 L60 240 L300 240 L300 300 L0 300 Z" fill="#123"/>'))
    shape = by_id(ell)["L"]
    assert sd.split_rows(shape.geom, 0.0) == sd.split_rows(shape.geom, 90.0) == 0.0
    assert sd.split_rows(shape.geom, 135.0) > 0.3
    # the wolf's cheeks keep whole rows (at 107 degrees a third were broken
    # and a seam ran down the cheek in the preview)
    plan = plan_of("wolf.svg")
    for cheek in ("cheek-l", "cheek-r"):
        s = by_id(plan)[cheek]
        assert sd.split_rows(s.geom, s.angle) < 0.1, (cheek, s.angle)
