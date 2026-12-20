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


def test_a_line_with_body_is_a_satin_and_a_plain_design_is_left_as_drawn():
    plan = sd.plan_design_bytes(LOGO)   # background, disc, a 3.2 mm bar and a 0.4 mm hairline
    assert [s.role for s in plan.shapes] == ["fill", "fill", "line", "line"]
    assert plan.thick_lines == ["bar"]
    assert by_id(plan)["bg"].angle == sd.BACKGROUND_ANGLE
    assert not plan.restructures
    assert sd.restructure(LOGO, plan) == (LOGO, [])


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
