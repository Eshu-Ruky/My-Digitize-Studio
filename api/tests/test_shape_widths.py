from types import SimpleNamespace

from app.services.digitizer import Digitizer, choose_hoop
from app.services.shape_widths import filled_shape_widths, stitched_shapes_mm

PX = 96 / 25.4


def svg(tmp_path, body, w=200, h=100):
    p = tmp_path / "d.svg"
    p.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}mm" height="{h}mm" '
                 f'viewBox="0 0 {w} {h}">{body}</svg>')
    return p


def test_widths_of_basic_shapes(tmp_path):
    p = svg(tmp_path, """
      <path id="bar" fill="#000" d="M0 0h100v5h-100z"/>
      <path id="block" fill="#000" d="M0 20h100v56h-100z"/>
      <path id="ring" fill="#000" fill-rule="evenodd" d="M150 50m-40 0a40 40 0 1 0 80 0a40 40 0 1 0-80 0z M150 50m-35 0a35 35 0 1 0 70 0a35 35 0 1 0-70 0z"/>
      <path id="nofill" fill="none" stroke="#000" d="M0 0h10"/>""")
    w = filled_shape_widths(p)
    assert set(w) == {"bar", "block", "ring"}
    assert abs(w["bar"]["inscribed"] - 5) < 0.2 and abs(w["bar"]["mean"] - 4.8) < 0.2
    assert abs(w["block"]["inscribed"] - 56) < 0.5 and w["block"]["mean"] > 30
    assert abs(w["ring"]["inscribed"] - 5) < 0.3 and abs(w["ring"]["mean"] - 5) < 0.3


def test_hoop_keeps_a_margin():
    assert choose_hoop(80, 50) == (100, 100)
    assert choose_hoop(100, 55) == (130, 180)
    assert choose_hoop(170, 120) == (130, 180)  # fits turned sideways


def test_design_bbox_includes_strokes(tmp_path):
    from app.services.shape_widths import design_bbox_mm
    p = svg(tmp_path, '<rect x="10" y="20" width="50" height="30" fill="#000"/>'
                      '<path d="M0 60 H80" stroke="#000" stroke-width="2" fill="none"/>')
    x0, y0, x1, y1 = design_bbox_mm(p)
    assert (round(x0), round(y0), round(x1), round(y1)) == (-1, 20, 81, 61)  # stroke half-width on every side


def test_satin_slivers_the_engine_cannot_plan_are_found(tmp_path):
    from app.services.shape_widths import unsewable_satins
    p = tmp_path / "d.svg"
    # px units, as the CLI writes its columns: two rails, then rungs
    p.write_text('<svg xmlns="http://www.w3.org/2000/svg" xmlns:inkstitch="http://inkstitch.org/namespace" '
                 'width="400" height="400" viewBox="0 0 400 400">'
                 '<path id="good" inkstitch:satin_column="True" d="M 10,10 L 10,60 M 20,10 L 20,60 M 8,30 L 22,30"/>'
                 # the sliver from inside a real "&": rails 0.03 mm long
                 '<path id="sliver" inkstitch:satin_column="True" '
                 'd="M 208.046,301.345 L 208.085,301.448 M 196.856,307.332 L 196.845,307.461"/>'
                 '<path id="one-rail" inkstitch:satin_column="True" d="M 10,100 L 60,100"/>'
                 '<path id="a-fill" fill="#000" d="M 0,0 L 0.1,0 L 0.1,0.1 Z"/></svg>')
    assert unsewable_satins(p) == ["sliver", "one-rail"]


def _letters(tmp_path, widths):
    """A px document with one upright bar per letter, `widths` mm wide and 6 mm tall."""
    bars = "".join(f'<path id="redraw-lettering-1-{n}" fill="#000" '
                   f'd="M{n * 20} 10h{w * PX:.3f}v{6 * PX:.3f}h-{w * PX:.3f}z"/>' for n, w in enumerate(widths, 1))
    (tmp_path / "design.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="400" height="100" viewBox="0 0 400 100">{bars}</svg>')
    line = SimpleNamespace(text="OAK", ids=[f"redraw-lettering-1-{n}" for n in range(1, len(widths) + 1)])
    job = SimpleNamespace(ws=SimpleNamespace(work=tmp_path), spec=SimpleNamespace(job_id="j"),
                          cli=SimpleNamespace(log=[]), warnings=[])
    return job, SimpleNamespace(lines=[line])


def test_thin_lettering_is_thickened_to_what_a_satin_can_sew(tmp_path):
    # 0.68 mm strokes: the engine sewed an S that thin as a single line of running stitch (2026-12-19)
    job, redraw = _letters(tmp_path, [0.68, 0.68, 0.70])
    assert Digitizer._thicken_lettering(job, redraw) is True
    widths = filled_shape_widths(tmp_path / "design.svg")
    assert all(0.9 <= w["inscribed"] <= 1.0 for w in widths.values())      # were 0.68 to 0.70
    assert job.cli.log[0]["step"] == "thicken lettering" and 0.1 < job.cli.log[0]["grow_mm"] <= 0.2
    assert any("slightly bolder" in w for w in job.warnings)


def test_lettering_thick_enough_is_left_alone_whatever_one_small_mark_measures(tmp_path):
    job, redraw = _letters(tmp_path, [1.2, 1.3, 0.7, 1.2])     # the 0.7 is a full stop
    before = (tmp_path / "design.svg").read_text()
    assert Digitizer._thicken_lettering(job, redraw) is False
    assert (tmp_path / "design.svg").read_text() == before and job.warnings == []


def test_stitched_shapes_tell_areas_from_lines(tmp_path):
    p = svg(tmp_path, """
      <path id="block" fill="#C8102E" d="M0 0h100v50h-100z"/>
      <path id="rule" stroke="#ffffff" stroke-width="3" d="M10 60h80"/>
      <path id="satin" fill="none" stroke="#195b3b" d="M0 70h50 M0 73h50 M10 70v3"/>""")
    shapes = stitched_shapes_mm(p)
    assert list(shapes) == ["block", "rule", "satin"]                    # document order: sewing order
    assert (shapes["block"]["line"], shapes["block"]["colour"]) == (False, "#c8102e")
    # an open line has no fill attribute, which SVG reads as black fill: it is still a line, in its stroke's colour
    assert (shapes["rule"]["line"], shapes["rule"]["colour"], len(shapes["rule"]["points"])) == (True, "#ffffff", 1)
    assert shapes["satin"]["line"] and len(shapes["satin"]["points"]) == 3
    assert [round(v) for v in shapes["rule"]["shape"].bounds] == [10, 60, 90, 60]
