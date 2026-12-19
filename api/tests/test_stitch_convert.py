"""The converter: real stitch files in, the same embroidery out.

The files in tests/stitch_files/ were sewn by the real engine (Ink/Stitch
through cli-anything-inkstitch) from the sample artwork: satin lettering, a
two-fill logo, a badge with fills and satin, and the wolf.
"""
from pathlib import Path

import pyembroidery
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import tools
from app.services import stitch_convert as sc
from app.store import STITCH_BUCKET

FILES = Path(__file__).parent / "stitch_files"
REAL = ["lettering.pes", "badge.pes", "logo.jef", "logo.exp", "logo.vp3", "wolf.dst"]
STITCHES = {"lettering.pes": 1309, "badge.pes": 5983, "logo.jef": 8395, "logo.exp": 8395,
            "logo.vp3": 8395, "wolf.dst": 16487}


@pytest.fixture
def client(settings, store):
    tools._hits.clear()
    with TestClient(app) as c:
        yield c


def post(client, name, target, data=None):
    data = (FILES / name).read_bytes() if data is None else data
    return client.post("/api/tools/convert", data={"target": target},
                       files={"file": (name, data, "application/octet-stream")})


@pytest.mark.parametrize("name", REAL)
@pytest.mark.parametrize("target", sc.WRITE_FORMATS)
def test_real_file_converts_stitch_for_stitch(name, target):
    result = sc.convert((FILES / name).read_bytes(), name, target, brand="TEST")
    assert len(result.source.points) == STITCHES[name]
    check = result.check
    assert check["ok"], check
    assert check["same_stitches"] and check["same_positions"] and check["same_size"]
    assert check["max_move_mm"] <= sc.POINT_TOLERANCE_MM
    assert check["same_color_stops"] and check["cuts_kept"]
    assert result.result.blocks == result.source.blocks
    assert result.filename == Path(name).stem + "." + target
    assert result.preview_png.startswith(b"\x89PNG")


@pytest.mark.parametrize("first,second", [(a, b) for a in sc.WRITE_FORMATS for b in sc.WRITE_FORMATS if a != b])
def test_every_pair_of_formats_both_ways(first, second, tmp_path):
    """badge.pes -> first -> second: twelve pairs, each still the badge."""
    original = sc.read_design(FILES / "badge.pes")
    one = sc.convert((FILES / "badge.pes").read_bytes(), "badge.pes", first)
    two = sc.convert(one.data, one.filename, second)
    assert two.check["ok"], two.check
    final = sc.compare(original, two.result)
    assert final["same_stitches"] and final["same_positions"] and final["same_color_stops"], final
    # every cut the first format could carry is still there
    assert one.result.cuts <= two.result.cuts


def pattern_with_trims():
    p = pyembroidery.EmbPattern()
    p.add_thread({"hex": "#C8102E", "name": "Red"})
    p.add_thread({"hex": "#1B2A4A", "name": "Navy"})
    for i in range(30):
        p.add_stitch_absolute(pyembroidery.STITCH, i * 20, 0)
    p.add_command(pyembroidery.TRIM)
    p.add_stitch_absolute(pyembroidery.JUMP, 0, 300)
    for i in range(30):
        p.add_stitch_absolute(pyembroidery.STITCH, i * 20, 300)
    p.add_command(pyembroidery.COLOR_CHANGE)
    p.add_stitch_absolute(pyembroidery.JUMP, 0, 600)
    for i in range(30):
        p.add_stitch_absolute(pyembroidery.STITCH, i * 20, 600)
    p.add_command(pyembroidery.END)
    return p


@pytest.mark.parametrize("source_fmt", sc.WRITE_FORMATS)
@pytest.mark.parametrize("target", sc.WRITE_FORMATS)
def test_trim_and_color_stop_survive(source_fmt, target, tmp_path):
    src = tmp_path / f"trims.{source_fmt}"
    pyembroidery.write(pattern_with_trims(), str(src))
    source = sc.read_design(src)
    assert len(source.points) == 90 and source.stops == {59} and 29 in source.cuts
    result = sc.convert(src.read_bytes(), src.name, target)
    assert result.check["ok"], result.check
    assert {29, 59} <= result.result.cuts and result.result.stops == {59}


def test_colors_and_notes():
    to_dst = sc.convert((FILES / "badge.pes").read_bytes(), "badge.pes", "dst", brand="TEST")
    assert to_dst.source.colors and len(to_dst.source.colors) == 2
    assert to_dst.result.colors is None
    assert "cannot hold thread colors" in to_dst.notes[0]
    assert "TEST color sheet" in to_dst.sheet and to_dst.source.colors[0] in to_dst.sheet
    assert "5,983" in to_dst.sheet

    from_dst = sc.convert((FILES / "wolf.dst").read_bytes(), "wolf.dst", "pes")
    assert from_dst.source.colors is None
    assert "holds no thread colors" in from_dst.notes[0]
    assert from_dst.preview_colors == [sc.SAMPLE_COLORS[i] for i in range(5)]
    assert "holds no thread colors" in from_dst.sheet
    # the PES gets five colours of its own, not the writer's random ones: same every time
    again = sc.convert((FILES / "wolf.dst").read_bytes(), "wolf.dst", "pes")
    assert from_dst.result.colors == again.result.colors and len(from_dst.result.colors) == 5


def test_compare_catches_a_changed_file():
    source = sc.read_design(FILES / "lettering.pes")
    moved = sc.read_design(FILES / "lettering.pes")
    moved.points[100] = (moved.points[100][0] + 0.5, moved.points[100][1])
    assert not sc.compare(source, moved)["ok"]
    short = sc.read_design(FILES / "lettering.pes")
    short.points.pop()
    assert not sc.compare(source, short)["same_stitches"]
    uncut = sc.read_design(FILES / "lettering.pes")
    uncut.cuts.clear()
    assert not sc.compare(source, uncut)["cuts_kept"]


def test_api_convert_then_download_needs_sign_in(client, store):
    r = post(client, "badge.pes", "dst")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["filename"] == "badge.dst" and body["sheet_filename"] == "badge-colors.txt"
    assert body["source"]["stitches"] == body["result"]["stitches"] == 5983
    assert body["source"]["format"] == "pes" and body["result"]["format"] == "dst"
    assert body["check"]["ok"] and body["preview"].startswith("data:image/png;base64,")
    file_id = body["id"]
    stored = store.download(STITCH_BUCKET, f"tools/{file_id}/badge.dst")
    assert len(pyembroidery.read_dst(__import__("io").BytesIO(stored)).stitches) > 5983

    url = f"/api/tools/files/{file_id}/download"
    assert client.get(url).status_code == 401
    assert client.get(url, headers={"X-Session-Token": "guest-0123456789abcdef"}).status_code == 401
    store.tokens["tok"] = "user-1"
    signed = {"Authorization": "Bearer tok"}
    got = client.get(url, headers=signed)
    assert got.status_code == 200 and got.json()["filename"] == "badge.dst"
    assert f"tools/{file_id}/badge.dst" in got.json()["url"]
    sheet = client.get(url + "?sheet=true", headers=signed)
    assert sheet.json()["filename"] == "badge-colors.txt"
    assert client.get("/api/tools/files/" + "0" * 32 + "/download", headers=signed).status_code == 404
    assert client.get("/api/tools/files/..%2Fx/download", headers=signed).status_code == 404


def test_api_expired_file_is_refused(client, store, monkeypatch):
    file_id = post(client, "lettering.pes", "jef").json()["id"]
    store.tokens["tok"] = "user-1"
    import json
    key = (STITCH_BUCKET, f"tools/{file_id}/meta.json")
    meta = json.loads(store.objects[key][0])
    meta["created_at"] = "2020-01-01T00:00:00+00:00"
    store.objects[key] = (json.dumps(meta).encode(), "application/json")
    r = client.get(f"/api/tools/files/{file_id}/download", headers={"Authorization": "Bearer tok"})
    assert r.status_code == 404 and "24 hours" in r.json()["detail"]


def test_api_refuses_what_it_cannot_convert(client, monkeypatch):
    assert post(client, "logo.svg", "dst", data=b"<svg/>").status_code == 415
    assert post(client, "badge.pes", "hus").status_code == 400
    bad = post(client, "broken.pes", "dst", data=b"not a stitch file at all")
    assert bad.status_code == 422 and "couldn't read" in bad.json()["detail"]
    monkeypatch.setattr(sc, "MAX_STITCHES", 1000)
    big = post(client, "badge.pes", "dst")
    assert big.status_code == 413 and "5,983 stitches" in big.json()["detail"]
    monkeypatch.setattr(sc, "MAX_BYTES", 1000)
    assert post(client, "badge.pes", "dst").status_code == 413


def test_api_never_hands_over_a_file_that_differs(client, store, monkeypatch):
    real = sc.compare
    monkeypatch.setattr(sc, "compare", lambda a, b: {**real(a, b), "ok": False})
    r = post(client, "badge.pes", "dst")
    assert r.status_code == 422 and "did not match" in r.json()["detail"]
    assert not [k for k in store.objects if k[1].startswith("tools/")]


def test_api_rate_limit(client, monkeypatch):
    monkeypatch.setattr(tools, "RATE_LIMIT", 2)
    assert post(client, "lettering.pes", "dst").status_code == 200
    assert post(client, "lettering.pes", "dst").status_code == 200
    assert post(client, "lettering.pes", "dst").status_code == 429
