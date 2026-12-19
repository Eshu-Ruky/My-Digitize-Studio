from app.services.digitizer import choose_hoop
from app.services.shape_widths import filled_shape_widths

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
