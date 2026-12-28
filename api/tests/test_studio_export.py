"""The Design Studio's export: free to edit, paid to save, first one free (Ruky, 2026-12-21)."""
import io
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.test_flow import H
from tests.test_free import signed_in

FILES = Path(__file__).parent / "stitch_files"


@pytest.fixture
def client(settings, store):
    with TestClient(app) as c:
        yield c


def export(client, headers=None, name="My badge", fmt="dst", data=None, preview=None):
    files = {"design": ("design.pes", data if data is not None else (FILES / "badge.pes").read_bytes(),
                        "application/octet-stream")}
    if preview is not None:
        files["preview"] = ("preview.png", preview, "image/png")
    return client.post("/api/studio/export", files=files, data={"name": name, "output_format": fmt},
                       headers=headers if headers is not None else H())


def test_export_becomes_a_priced_preview_that_needs_paying(client, store):
    r = export(client)
    assert r.status_code == 200, r.text
    job_id = r.json()["job_id"]
    assert r.json()["price_total_cents"] > 0

    job = client.get(f"/api/jobs/{job_id}", headers=H()).json()
    assert job["status"] == "preview_ready" and job["output_format"] == "dst"
    assert job["artwork_kind"] == "studio" and job["watermarked_preview_url"]
    meta = job["stitch_metadata"]
    assert meta["stitch_count"] > 100 and meta["color_stops"]
    assert job["target_width_mm"] == meta["width_mm"] > 10

    # saving the machine file is paid: no download yet, for the owner or anyone else
    assert client.get(f"/api/jobs/{job_id}/download", headers=H()).status_code == 402
    assert client.get(f"/api/jobs/{job_id}", headers=H("guest-ffffffffffffffff")).status_code == 404

    # the first one is free once signed in (the existing free claim)
    auth = {**H(), **signed_in(store)}
    client.post("/api/claim", headers=auth)
    r = client.post("/api/free-order", json={"job_id": job_id}, headers=auth)
    assert r.status_code == 200, r.text
    r = client.get(f"/api/jobs/{job_id}/download?bundle=true", headers=auth)
    assert r.status_code == 200 and r.json()["filename"] == "My badge-all-formats.zip"
    key = store.get_job(job_id)["stitch_bundle_path"]
    with zipfile.ZipFile(io.BytesIO(store.download("stitch-files", key))) as z:
        assert sorted(n.rsplit(".", 1)[1] for n in z.namelist()) == ["dst", "exp", "jef", "pes", "txt", "vp3", "xxx"]

    # the second export is not free
    job2 = export(client, headers=auth).json()["job_id"]
    assert client.post("/api/free-order", json={"job_id": job2}, headers=auth).status_code != 200


def test_vp3_keeps_its_thread_colours(client, store):
    r = client.post("/api/studio/export", headers=H(), data={"name": "logo", "output_format": "pes"},
                    files={"design": ("design.vp3", (FILES / "logo.vp3").read_bytes(), "application/octet-stream")})
    assert r.status_code == 200, r.text
    stops = store.get_job(r.json()["job_id"])["stitch_metadata"]["color_stops"]
    assert [s["color"].lower() for s in stops] == ["#c8102e", "#1f3a5f", "#ffffff"]


def test_studio_picture_is_used_when_sent(client, store):
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGBA", (40, 30), (200, 20, 20, 255)).save(buf, "PNG")
    job_id = export(client, preview=buf.getvalue()).json()["job_id"]
    png = store.download("previews", store.get_job(job_id)["preview_path"])
    assert Image.open(io.BytesIO(png)).size == (40, 30)


@pytest.mark.parametrize("data,status", [(b"not a stitch file", 422), (b"", 422)])
def test_bad_files_are_refused(client, data, status):
    assert export(client, data=data).status_code in (status, 415)


def test_guest_needs_a_session_token(client):
    assert export(client, headers={}).status_code == 422


def _hus_export(client, fmt="hus", hus=None):
    files = {"design": ("design.pes", (FILES / "badge.pes").read_bytes(), "application/octet-stream")}
    if hus is not None:
        files["hus"] = ("design.hus", hus, "application/octet-stream")
    return client.post("/api/studio/export", files=files, data={"name": "badge", "output_format": fmt}, headers=H())


@pytest.mark.parametrize("fmt", ["vp3", "xxx"])
def test_viking_and_singer_files_are_made_here(client, store, fmt):
    r = export(client, fmt=fmt)
    assert r.status_code == 200, r.text
    job = store.get_job(r.json()["job_id"])
    assert job["stitch_file_path"].endswith(f".{fmt}") and job["stitch_metadata"]["format"] == fmt


def test_hus_comes_from_the_studio_and_must_match(client, store):
    # badge.hus is the studio's own HUS of badge.pes (no HUS writer on the server)
    hus = (FILES / "badge.hus").read_bytes()
    r = _hus_export(client, hus=hus)
    assert r.status_code == 200, r.text
    job = store.get_job(r.json()["job_id"])
    assert store.download("stitch-files", job["stitch_file_path"]) == hus
    with zipfile.ZipFile(io.BytesIO(store.download("stitch-files", job["stitch_bundle_path"]))) as z:
        assert "badge.hus" in z.namelist() and "badge.hus" in z.read("badge-threads.txt").decode()

    assert _hus_export(client).status_code == 422  # asked for HUS, sent none
    assert _hus_export(client, hus=hus[: len(hus) // 2]).status_code == 422  # not the same design
    # any other format still gets the HUS in its bundle when the studio sends it
    job = store.get_job(_hus_export(client, fmt="pes", hus=hus).json()["job_id"])
    with zipfile.ZipFile(io.BytesIO(store.download("stitch-files", job["stitch_bundle_path"]))) as z:
        assert "badge.hus" in z.namelist()


def test_a_design_split_over_hoopings(client, store):
    logo = (FILES / "logo.vp3").read_bytes()
    files = [("design", ("design.pes", (FILES / "badge.pes").read_bytes(), "application/octet-stream")),
             ("hooping", ("h1.vp3", logo, "application/octet-stream")),
             ("hooping", ("h2.vp3", logo, "application/octet-stream"))]
    r = client.post("/api/studio/export", files=files, data={"name": "big", "output_format": "jef"}, headers=H())
    assert r.status_code == 200, r.text
    job = store.get_job(r.json()["job_id"])
    assert job["stitch_metadata"]["hoopings"] == 2
    assert job["stitch_file_path"].endswith("big-2-hoopings-jef.zip")
    with zipfile.ZipFile(io.BytesIO(store.download("stitch-files", job["stitch_file_path"]))) as z:
        assert sorted(z.namelist()) == ["big-hooping-1-of-2.jef", "big-hooping-2-of-2.jef", "big-threads.txt"]
        assert "Hoopings: 2" in z.read("big-threads.txt").decode()
    with zipfile.ZipFile(io.BytesIO(store.download("stitch-files", job["stitch_bundle_path"]))) as z:
        assert "hoopings/big-hooping-2-of-2.vp3" in z.namelist()

    # HUS hoopings must come with the studio's HUS of each one
    r = client.post("/api/studio/export", files=files, data={"name": "big", "output_format": "hus"}, headers=H())
    assert r.status_code == 422
    one = files[:2]
    assert client.post("/api/studio/export", files=one, data={"name": "big"}, headers=H()).status_code == 422


def test_team_names_make_one_file_per_name(client, store):
    logo = (FILES / "logo.vp3").read_bytes()
    files = [("design", ("design.pes", (FILES / "badge.pes").read_bytes(), "application/octet-stream")),
             ("team", ("n1.vp3", logo, "application/octet-stream")),
             ("team", ("n2.vp3", logo, "application/octet-stream")),
             ("team", ("n3.vp3", logo, "application/octet-stream"))]
    data = {"name": "jersey", "output_format": "dst", "team_name": ["J. Smith", "Ana", "Ana"]}
    r = client.post("/api/studio/export", files=files, data=data, headers=H())
    assert r.status_code == 200, r.text
    job = store.get_job(r.json()["job_id"])
    assert job["stitch_metadata"]["names"] == ["J. Smith", "Ana", "Ana"]
    assert job["stitch_file_path"].endswith("jersey-3-names-dst.zip")
    with zipfile.ZipFile(io.BytesIO(store.download("stitch-files", job["stitch_file_path"]))) as z:
        assert sorted(z.namelist()) == ["jersey-Ana-2.dst", "jersey-Ana.dst", "jersey-J-Smith.dst", "jersey-threads.txt"]
    with zipfile.ZipFile(io.BytesIO(store.download("stitch-files", job["stitch_bundle_path"]))) as z:
        assert "names/jersey-J-Smith.pes" in z.namelist()

    # every file needs its name; HUS needs the studio's HUS files; not with hoopings
    bad = dict(data, team_name=["one", "two"])
    assert client.post("/api/studio/export", files=files, data=bad, headers=H()).status_code == 422
    assert client.post("/api/studio/export", files=files, data=dict(data, output_format="hus"), headers=H()).status_code == 422
    both = files + [("hooping", ("h1.vp3", logo, "application/octet-stream")), ("hooping", ("h2.vp3", logo, "application/octet-stream"))]
    assert client.post("/api/studio/export", files=both, data=data, headers=H()).status_code == 422
