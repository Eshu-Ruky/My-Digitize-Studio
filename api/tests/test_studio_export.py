"""The Design Studio's export: free to edit, paid to save, first one free (Ruky, 2026-12-21)."""
import io
import json
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import cli_calls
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
        assert sorted(n.rsplit(".", 1)[1] for n in z.namelist()) == ["dst", "exp", "hus", "jef", "pes", "txt", "vp3", "xxx"]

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


@pytest.mark.parametrize("fmt", ["vp3", "xxx", "hus"])
def test_viking_and_singer_files_are_made_here(client, store, fmt):
    r = export(client, fmt=fmt)
    assert r.status_code == 200, r.text
    job = store.get_job(r.json()["job_id"])
    assert job["stitch_file_path"].endswith(f".{fmt}") and job["stitch_metadata"]["format"] == fmt


def test_hus_is_the_same_embroidery_as_the_editors_own(tmp_path):
    # badge.hus was written by the editor from badge.pes
    from app.services.hus_writer import write_hus
    from app.services.stitch_convert import _read, compare, read_design
    ours = tmp_path / "ours.hus"
    ours.write_bytes(write_hus(_read(FILES / "badge.pes")))
    editors = read_design(FILES / "badge.hus")
    assert compare(editors, read_design(ours))["ok"]
    assert compare(read_design(FILES / "logo.vp3"), read_design(ours))["ok"] is False


def test_hus_splits_long_moves_and_keeps_long_designs(tmp_path):
    import pyembroidery
    from app.services.hus_writer import write_hus
    p = pyembroidery.EmbPattern()
    p.add_thread("#FF0000")
    for i in range(70_000):  # more than one compressed block holds
        p.add_stitch_absolute(pyembroidery.STITCH, (i % 2) * 40, i // 100)
    p.add_command(pyembroidery.TRIM)
    p.add_stitch_absolute(pyembroidery.STITCH, 900, -900)
    p.end()
    out = tmp_path / "big.hus"
    out.write_bytes(write_hus(p))
    back = [s for s in pyembroidery.read(str(out)).stitches if s[2] & 0xFF == pyembroidery.STITCH]
    assert len(back) == 70_001
    assert (back[-1][0] - back[0][0], back[-1][1] - back[0][1]) == (900, -900)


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

    r = client.post("/api/studio/export", files=files, data={"name": "big", "output_format": "hus"}, headers=H())
    assert r.status_code == 200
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

    # every file needs its name; not with hoopings
    bad = dict(data, team_name=["one", "two"])
    assert client.post("/api/studio/export", files=files, data=bad, headers=H()).status_code == 422
    both = files + [("hooping", ("h1.vp3", logo, "application/octet-stream")), ("hooping", ("h2.vp3", logo, "application/octet-stream"))]
    assert client.post("/api/studio/export", files=both, data=data, headers=H()).status_code == 422


# ---------------------------------------------------------------------------
# Sewn by the engine. The fake CLI's import-design "sews" the stitch file a project names.
# ---------------------------------------------------------------------------
def project_of(stitch_file):
    return json.dumps({"format": "tatami-project", "fake_stitches": str(stitch_file)}).encode()


def engine_export(client, sewn, *, design="logo.vp3", fmt="dst", extra=(), **data):
    files = [("design", ("design.vp3", (FILES / design).read_bytes(), "application/octet-stream")),
             ("project", ("design.tatami.json", project_of(sewn), "application/json")), *extra]
    r = client.post("/api/studio/export", files=files, data={"name": "logo", "output_format": fmt, **data}, headers=H())
    assert r.status_code == 200, r.text
    return r.json()["job_id"]


def moved_logo(tmp_path):
    """The logo with one stitch more: the same design, told apart by its stitch count."""
    import pyembroidery
    p = pyembroidery.read(str(FILES / "logo.vp3"))
    first = next(s for s in p.stitches if s[2] & 0xFF == pyembroidery.STITCH)
    p.stitches.insert(p.stitches.index(first), [first[0] + 5, first[1], pyembroidery.STITCH])
    out = tmp_path / "engine.vp3"
    pyembroidery.write(p, str(out))
    return out


@pytest.mark.parametrize("fmt", ["dst", "hus"])
def test_the_engine_sews_a_saved_design(client, store, settings, tmp_path, fmt):
    r = client.post("/api/studio/export", headers=H(), data={"name": "logo", "output_format": fmt},  # stitches only
                    files={"design": ("design.vp3", (FILES / "logo.vp3").read_bytes(), "application/octet-stream")})
    own = store.get_job(r.json()["job_id"])
    assert own["stitch_metadata"]["sewn_by"] == "studio" and not cli_calls(tmp_path)

    job = store.get_job(engine_export(client, moved_logo(tmp_path), fmt=fmt))
    assert job["status"] == "preview_ready"
    assert job["stitch_metadata"]["sewn_by"] == "engine", job["pipeline_log"]
    assert job["price_total_cents"] == own["price_total_cents"]
    assert [c[:2] for c in cli_calls(tmp_path)] == [["document", "import-design"], ["export", "file"]]
    with zipfile.ZipFile(io.BytesIO(store.download("stitch-files", job["stitch_bundle_path"]))) as z:
        assert z.read(f"logo.{fmt}") == store.download("stitch-files", job["stitch_file_path"])
        assert {n.rsplit(".", 1)[1] for n in z.namelist()} == {"dst", "exp", "hus", "jef", "pes", "txt", "vp3", "xxx"}
    assert job["stitch_metadata"]["stitch_count"] == own["stitch_metadata"]["stitch_count"] + 1


def test_the_preview_waits_for_the_engine(client, store, settings, tmp_path, monkeypatch):
    from app.routers import studio
    started = []
    monkeypatch.setattr(studio, "start_studio_job", lambda job_id, **_: started.append(job_id))
    job_id = engine_export(client, moved_logo(tmp_path))
    assert started == [job_id] and store.get_job(job_id)["status"] == "queued"
    from app.services.studio_job import run_studio_job
    assert run_studio_job(job_id, store=store, settings=settings) == "preview_ready"
    assert run_studio_job(job_id, store=store, settings=settings) == "preview_ready"  # a repeated task
    assert len(cli_calls(tmp_path)) == 2


def _keeps_the_studios(store, job_id):
    job = store.get_job(job_id)
    assert job["status"] == "preview_ready" and job["stitch_metadata"]["sewn_by"] == "studio"
    assert store.download("stitch-files", job["stitch_file_path"]) and not job.get("error_message")
    return json.dumps(job.get("pipeline_log"))


def test_a_save_survives_an_engine_failure(client, store, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_CLI_FAIL", "document import-design")
    assert "engine exploded" in _keeps_the_studios(store, engine_export(client, moved_logo(tmp_path)))
    monkeypatch.delenv("FAKE_CLI_FAIL")
    # another design came back: another size, other colors
    assert "asked" in _keeps_the_studios(store, engine_export(client, FILES / "badge.pes"))

    from app.routers import studio

    def boom(*_a, **_k):
        raise RuntimeError("no queue")
    monkeypatch.setattr(studio, "start_studio_job", boom)
    _keeps_the_studios(store, engine_export(client, moved_logo(tmp_path)))


def test_the_engine_sews_every_team_name_or_none(client, store, settings, tmp_path):
    vp3, sewn = (FILES / "logo.vp3").read_bytes(), moved_logo(tmp_path)
    names = [("team", (f"{i}.vp3", vp3, "application/octet-stream")) for i in range(2)]
    projects = [("team_project", (f"{i}.json", project_of(sewn), "application/json")) for i in range(2)]
    job = store.get_job(engine_export(client, sewn, extra=names + projects, team_name=["Ana", "Bo"]))
    assert job["stitch_metadata"]["sewn_by"] == "engine" and job["stitch_metadata"]["names"] == ["Ana", "Bo"]
    with zipfile.ZipFile(io.BytesIO(store.download("stitch-files", job["stitch_file_path"]))) as z:
        assert sorted(z.namelist()) == ["logo-Ana.dst", "logo-Bo.dst", "logo-threads.txt"]
    assert len(cli_calls(tmp_path)) == 6
    # one name came without its design: all keep the studio's stitches
    _keeps_the_studios(store, engine_export(client, sewn, extra=names + projects[:1], team_name=["Ana", "Bo"]))
