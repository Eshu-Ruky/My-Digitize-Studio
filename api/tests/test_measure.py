from fastapi.testclient import TestClient

from app.main import app

# 100 x 50 mm: a 2 mm bar and a 6 mm bar, the second without an id
SVG = (b"<svg xmlns='http://www.w3.org/2000/svg' width='100mm' height='50mm' viewBox='0 0 100 50'>"
       b"<path id='a' fill='#000' d='M0 0h100v2H0z'/>"
       b"<rect fill='#f00' x='0' y='44' width='100' height='6'/></svg>")


def test_measure_svg_reports_box_and_shape_widths(settings, store):
    with TestClient(app) as c:
        r = c.post("/api/measure-svg", files={"artwork": ("logo.svg", SVG, "image/svg+xml")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert [round(v) for v in body["box_mm"]] == [100, 50]
    assert [round(v, 1) for v in body["widths_mm"]] == [2.0, 5.7]  # 2 x area / perimeter


def test_measure_svg_refuses_garbage(settings, store):
    with TestClient(app) as c:
        r = c.post("/api/measure-svg", files={"artwork": ("x.svg", b"not svg", "image/svg+xml")})
    assert r.status_code == 422
