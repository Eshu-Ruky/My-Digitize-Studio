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
        assert sorted(n.rsplit(".", 1)[1] for n in z.namelist()) == ["dst", "exp", "jef", "pes", "txt"]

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
