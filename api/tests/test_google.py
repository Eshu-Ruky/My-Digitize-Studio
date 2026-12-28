"""The Google setup: Cloud Tasks job flow, account routes, GoogleStore, token checks."""
import datetime
import os
import time
import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import config
from app.google_store import FirebaseTokenVerifier, GoogleStore, _decode, _encode
from app.main import app
from app.routers import internal
from app.services import job_queue
from app.store import STITCH_BUCKET
from tests.test_flow import SVG, TOKEN, H, upload


@pytest.fixture
def client(settings, store):
    with TestClient(app) as c:
        yield c


# ---------------------------------------------------------------------------
# Signed-in customers: My Files and guest claiming through the API
# ---------------------------------------------------------------------------
def test_claim_moves_only_unowned_guest_rows_and_lists_my_jobs(client, store):
    mine = upload(client).json()["job_id"]
    store.tokens["tok-1"] = "user-1"
    store.tokens["tok-2"] = "user-2"
    other = store.insert_job({"session_token": TOKEN, "user_id": "user-2", "mode": "standard",
                              "output_format": "dst", "target_width_mm": 10, "target_height_mm": 10})

    assert client.get("/api/me/jobs", headers=H()).status_code == 401
    r = client.post("/api/claim", headers={**H(), "Authorization": "Bearer tok-1"})
    assert r.json() == {"claimed_jobs": 1, "claimed_orders": 0}
    assert store.jobs[other["id"]]["user_id"] == "user-2"  # never moved

    jobs = client.get("/api/me/jobs", headers={"Authorization": "Bearer tok-1"}).json()["jobs"]
    assert [j["id"] for j in jobs] == [mine]
    assert "session_token" not in jobs[0] and "stitch_file_path" not in jobs[0]
    assert jobs[0]["watermarked_preview_url"].startswith("memory://previews/")
    # claiming again changes nothing
    r = client.post("/api/claim", headers={**H(), "Authorization": "Bearer tok-1"})
    assert r.json() == {"claimed_jobs": 0, "claimed_orders": 0}


# ---------------------------------------------------------------------------
# JOB_RUNNER=cloud_tasks: the upload queues a task; the worker runs it
# ---------------------------------------------------------------------------
@pytest.fixture
def tasks_settings(settings, monkeypatch):
    monkeypatch.setenv("JOB_RUNNER", "cloud_tasks")
    monkeypatch.setenv("TASKS_QUEUE", "projects/p/locations/us-central1/queues/digitize")
    monkeypatch.setenv("TASKS_WORKER_URL", "https://worker.example.run.app/")
    monkeypatch.setenv("TASKS_SERVICE_ACCOUNT", "tasks@p.iam.gserviceaccount.com")
    config.get_settings.cache_clear()
    yield config.get_settings()
    config.get_settings.cache_clear()


class FakeTasks:
    def __init__(self):
        self.created = []

    def create_task(self, parent, task):
        self.created.append((parent, task))


def test_cloud_tasks_queues_the_job_and_the_worker_runs_it(tasks_settings, store, monkeypatch):
    fake = FakeTasks()
    real_create = job_queue._create_task
    monkeypatch.setattr(job_queue, "_create_task",
                        lambda job_id, settings, client=None: real_create(job_id, settings, fake))
    with TestClient(app) as c:
        r = upload(c, files={"artwork": ("Logo.SVG", SVG, "image/svg+xml")})
        assert r.status_code == 202, r.text
        job_id = r.json()["job_id"]
        assert c.get(f"/api/jobs/{job_id}", headers=H()).json()["status"] == "queued"

    # the task: the worker's URL, signed as the tasks account, 30 minutes
    parent, task = fake.created[0]
    assert parent == "projects/p/locations/us-central1/queues/digitize"
    http = task["http_request"]
    assert http["url"] == f"https://worker.example.run.app/internal/jobs/{job_id}/run"
    assert http["oidc_token"] == {"service_account_email": "tasks@p.iam.gserviceaccount.com",
                                  "audience": "https://worker.example.run.app"}
    assert task["dispatch_deadline"] == {"seconds": 1800}
    # the artwork went to private storage and the API's local copy is gone
    assert store.objects[(STITCH_BUCKET, f"inputs/{job_id}/artwork.svg")][0] == SVG
    assert not (tasks_settings.jobs_root / job_id).exists()

    worker = FastAPI()
    worker.include_router(internal.router)
    with TestClient(worker) as w:
        r = w.post(f"/internal/jobs/{job_id}/run")
        assert r.json() == {"job_id": job_id, "status": "preview_ready"}
        assert store.jobs[job_id]["stitch_file_path"] == f"{job_id}/design.dst"
        # a repeated task does nothing
        store.jobs[job_id]["pipeline_log"] = ["kept"]
        assert w.post(f"/internal/jobs/{job_id}/run").json()["status"] == "preview_ready"
        assert store.jobs[job_id]["pipeline_log"] == ["kept"]


def test_a_studio_design_is_sewn_by_the_worker(tasks_settings, store):
    fake = FakeTasks()
    job_queue._create_task("j1", tasks_settings, fake, path="/internal/studio/j1/run")
    assert fake.created[0][1]["http_request"]["url"] == "https://worker.example.run.app/internal/studio/j1/run"
    # its design is gone from storage: the files the studio made itself stay
    job = store.insert_job({"session_token": TOKEN, "mode": "standard", "output_format": "dst", "artwork_kind": "studio",
                            "target_width_mm": 50, "target_height_mm": 50, "artwork_filename": "a.pes"})
    store.update_job(job["id"], {"status": "queued", "stitch_file_path": "kept.dst"})
    worker = FastAPI()
    worker.include_router(internal.router)
    with TestClient(worker) as w:
        assert w.post(f"/internal/studio/{job['id']}/run").json()["status"] == "preview_ready"
        assert w.post("/internal/studio/none/run").json()["status"] == "missing"
    assert store.jobs[job["id"]]["stitch_file_path"] == "kept.dst"


def test_worker_reports_a_lost_upload_plainly(tasks_settings, store):
    job = store.insert_job({"session_token": TOKEN, "mode": "standard", "output_format": "dst",
                            "target_width_mm": 50, "target_height_mm": 50, "artwork_filename": "a.png"})
    worker = FastAPI()
    worker.include_router(internal.router)
    with TestClient(worker) as w:
        assert w.post(f"/internal/jobs/{job['id']}/run").json()["status"] == "failed"
    assert "upload your artwork again" in store.jobs[job["id"]]["error_message"]


def test_a_queue_failure_fails_the_job_instead_of_hanging(tasks_settings, store, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("queue down")

    monkeypatch.setattr(job_queue, "_create_task", boom)
    with TestClient(app) as c:
        r = upload(c)
    assert r.status_code == 503
    (job,) = store.jobs.values()
    assert job["status"] == "failed"


def test_cloud_tasks_needs_its_settings(settings, monkeypatch):
    monkeypatch.setenv("JOB_RUNNER", "cloud_tasks")
    config.get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="TASKS_QUEUE"):
        job_queue._create_task("x", config.get_settings(), FakeTasks())


# ---------------------------------------------------------------------------
# GoogleStore
# ---------------------------------------------------------------------------
def test_json_fields_round_trip_and_nested_lists_survive():
    row = {"stitch_metadata": {"color_stops": [[1, 2], [3, 4]]}, "status": "queued",
           "pipeline_log": [{"step": i, "out": "x" * 1000} for i in range(600)]}
    enc = _encode(row)
    assert isinstance(enc["stitch_metadata"], str) and len(enc["pipeline_log"]) <= 300_100
    dec = _decode(enc)
    assert dec["stitch_metadata"] == row["stitch_metadata"]
    assert dec["pipeline_log"][-1] == row["pipeline_log"][-1]  # newest steps kept
    assert dec["pipeline_log"][0] == {"note": "earlier steps trimmed"}


class FakeBlob:
    def __init__(self, objects, bucket, path):
        self.objects, self.key = objects, (bucket, path)

    def upload_from_string(self, data, content_type):
        self.objects[self.key] = (data, content_type)

    def download_as_bytes(self):
        return self.objects[self.key][0]

    def generate_signed_url(self, **kwargs):
        return f"https://signed/{self.key[0]}/{self.key[1]}?{sorted(kwargs)}"


class FakeGcs:
    def __init__(self):
        self.objects = {}

    def bucket(self, name):
        gcs = self

        class B:
            def blob(self, path):
                return FakeBlob(gcs.objects, name, path)
        return B()


class FakeVerifier:
    def user_id(self, token):
        return {"good": "uid-1"}.get(token)


@pytest.fixture
def gstore():
    if not os.environ.get("FIRESTORE_EMULATOR_HOST"):
        pytest.skip("Firestore emulator not running (gcloud emulators firestore start)")
    from google.cloud import firestore

    db = firestore.Client(project=f"test-{uuid.uuid4().hex[:8]}")
    return GoogleStore(project_id=db.project, previews_bucket="pv-bucket", files_bucket="files-bucket",
                       firestore_client=db, storage_client=FakeGcs(), verifier=FakeVerifier())


def test_google_store_rows(gstore):
    job = gstore.insert_job({"session_token": TOKEN, "mode": "standard", "output_format": "dst",
                             "target_width_mm": 100.0, "target_height_mm": 80.0,
                             "color_overrides": {"#c8102e": "#000080"}})
    assert job["status"] == "queued" and job["is_paid"] is False and job["color_overrides"]
    got = gstore.get_job(job["id"])
    assert got["color_overrides"] == {"#c8102e": "#000080"} and got["created_at"] == job["created_at"]
    upd = gstore.update_job(job["id"], {"status": "preview_ready",
                                        "stitch_metadata": {"stops": [[0, 1]]}})
    assert upd["stitch_metadata"] == {"stops": [[0, 1]]} and upd["updated_at"] >= job["updated_at"]
    assert gstore.get_job("nope") is None

    order = gstore.insert_order({"job_id": job["id"], "session_token": TOKEN,
                                 "amount_total_cents": 1500, "line_items": [{"name": "x"}]})
    assert order["status"] == "pending" and len(order["download_token"]) == 48
    gstore.update_order(order["id"], {"stripe_session_id": "cs_1"})
    assert gstore.get_order_by_stripe_session("cs_1")["id"] == order["id"]
    assert gstore.paid_order_for_job(job["id"]) is None
    gstore.update_order(order["id"], {"status": "paid"})
    assert gstore.paid_order_for_job(job["id"])["line_items"] == [{"name": "x"}]

    taken = gstore.insert_job({"session_token": TOKEN, "user_id": "uid-2", "mode": "standard",
                               "output_format": "dst", "target_width_mm": 1, "target_height_mm": 1})
    assert gstore.claim_guest_session("uid-1", TOKEN) == (1, 1)
    assert gstore.get_job(taken["id"])["user_id"] == "uid-2"
    assert gstore.claim_guest_session("uid-1", TOKEN) == (0, 0)
    time.sleep(0.01)
    newer = gstore.insert_job({"user_id": "uid-1", "mode": "3d_puff", "output_format": "pes",
                               "target_width_mm": 1, "target_height_mm": 1})
    assert [j["id"] for j in gstore.list_jobs_for_user("uid-1")] == [newer["id"], job["id"]]

    assert gstore.fail_stale_jobs() == 2  # the two still queued
    assert gstore.get_job(newer["id"])["status"] == "failed"


def test_google_store_files_and_tokens(gstore):
    gstore.upload("previews", "j/preview.png", b"png", "image/png")
    assert gstore.public_url("previews", "j/preview.png") == \
        "https://storage.googleapis.com/pv-bucket/j/preview.png"
    gstore.upload("stitch-files", "j/design.dst", b"dst", "application/octet-stream")
    assert gstore.download("stitch-files", "j/design.dst") == b"dst"
    assert gstore.gcs.objects[("files-bucket", "j/design.dst")][0] == b"dst"
    url = gstore.signed_url("stitch-files", "j/design.dst", 300, download_name="design.dst")
    assert url.startswith("https://signed/files-bucket/j/design.dst")
    assert gstore.user_id_for_access_token("good") == "uid-1"
    assert gstore.user_id_for_access_token("bad") is None


def test_signed_url_signs_with_a_cloud_platform_token(monkeypatch):
    """On Cloud Run the storage client's token only carries storage scopes and
    the IAM signBlob API refuses it, so download links are signed with a
    separate cloud-platform token (the live error of 2026-12-21)."""
    import google.auth

    asked = {}

    class NoKeyCredentials:  # like Cloud Run's: no private key, no sign_bytes
        token = "storage-only-token"
        service_account_email = "run@example.iam.gserviceaccount.com"

    class Signer:
        service_account_email = "run@example.iam.gserviceaccount.com"
        token = None
        refreshed = 0

        @property
        def valid(self):
            return self.token is not None

        def refresh(self, request):
            self.refreshed += 1
            self.token = "cloud-platform-token"

    signer = Signer()

    def fake_default(scopes=None, **_):
        asked["scopes"] = scopes
        return signer, "proj"

    monkeypatch.setattr(google.auth, "default", fake_default)
    seen = []

    class RecordingBlob(FakeBlob):
        def generate_signed_url(self, **kwargs):
            seen.append(kwargs)
            return "https://signed/ok"

    gcs = FakeGcs()
    gcs._credentials = NoKeyCredentials()
    gcs.bucket = lambda name: type("B", (), {"blob": lambda self, path: RecordingBlob(gcs.objects, name, path)})()
    store = GoogleStore(project_id="p", previews_bucket="pv", files_bucket="files", signing_account="",
                        firestore_client=object(), storage_client=gcs, verifier=FakeVerifier())

    assert store.signed_url("stitch-files", "j/design.zip", 300, download_name="design.zip") == "https://signed/ok"
    store.signed_url("stitch-files", "j/design.dst", 300)
    assert asked["scopes"] == ["https://www.googleapis.com/auth/cloud-platform"]
    assert seen[0]["access_token"] == "cloud-platform-token"
    assert seen[0]["service_account_email"] == "run@example.iam.gserviceaccount.com"
    assert signer.refreshed == 1  # reused while still valid


# ---------------------------------------------------------------------------
# Firebase ID tokens
# ---------------------------------------------------------------------------
def _key_and_cert():
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "test")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(1).not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=1)).sign(key, hashes.SHA256()))
    pem_key = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption())
    return pem_key, cert.public_bytes(serialization.Encoding.PEM).decode()


def test_firebase_tokens_are_checked_for_signature_audience_issuer_and_expiry():
    from google.auth import crypt, jwt

    pem_key, cert = _key_and_cert()
    signer = crypt.RSASigner.from_string(pem_key, key_id="kid1")
    verifier = FirebaseTokenVerifier("flossbox-test")
    verifier._certs, verifier._fetched = {"kid1": cert}, time.time()

    def token(**over):
        now = int(time.time())
        claims = {"iss": "https://securetoken.google.com/flossbox-test", "aud": "flossbox-test",
                  "sub": "uid-42", "iat": now, "exp": now + 3600, **over}
        return jwt.encode(signer, claims).decode()

    assert verifier.user_id(token()) == "uid-42"
    assert verifier.user_id(token(aud="other-project")) is None
    assert verifier.user_id(token(iss="https://securetoken.google.com/other")) is None
    assert verifier.user_id(token(exp=int(time.time()) - 60, iat=int(time.time()) - 4000)) is None
    assert verifier.user_id(token(sub="")) is None
    other_key, _ = _key_and_cert()
    forged = jwt.encode(crypt.RSASigner.from_string(other_key, key_id="kid1"),
                        {"iss": "https://securetoken.google.com/flossbox-test", "aud": "flossbox-test",
                         "sub": "uid-42", "iat": int(time.time()), "exp": int(time.time()) + 60}).decode()
    assert verifier.user_id(forged) is None
    assert verifier.user_id("not-a-token") is None


# ---------------------------------------------------------------------------
# Supabase -> Google copy script
# ---------------------------------------------------------------------------
def test_migration_keeps_ids_owners_and_google_links(gstore):
    import types

    from scripts.migrate_supabase_to_google import copy_rows, file_keys, firebase_user_records

    google_user = types.SimpleNamespace(
        id="5f0c-uuid", email="a@example.com", email_confirmed_at="2026-12-14",
        identities=[types.SimpleNamespace(provider="google", identity_data={"sub": "1077"}, id="1077")])
    password_user = types.SimpleNamespace(id="7aa1-uuid", email="b@example.com",
                                          email_confirmed_at=None, identities=[])
    g, p = firebase_user_records([google_user, password_user])
    assert g.uid == "5f0c-uuid" and g.email_verified
    assert g.provider_data[0].provider_id == "google.com" and g.provider_data[0].uid == "1077"
    assert p.uid == "7aa1-uuid" and not p.email_verified and not p.provider_data

    rows = [{"id": "job-1", "user_id": "5f0c-uuid", "created_at": "2026-12-14T10:00:00+00:00",
             "status": "preview_ready", "stitch_metadata": {"stops": [[1, 2]]},
             "preview_path": "job-1/preview.png", "stitch_file_path": "job-1/design.dst",
             "stitch_bundle_path": None}]
    assert copy_rows(gstore.db, "digitize_jobs", rows) == 1
    got = gstore.get_job("job-1")
    assert got["stitch_metadata"] == {"stops": [[1, 2]]}
    assert [j["id"] for j in gstore.list_jobs_for_user("5f0c-uuid")] == ["job-1"]
    assert file_keys(rows) == [("previews", "job-1/preview.png"), ("stitch-files", "job-1/design.dst")]


def test_google_store_free_design_claims(gstore):
    keys = ["uid_aaa", "mail_bbb", "dev_ccc"]
    record = {"user_id": "uid-1", "job_id": "j1", "ip_hash": "ip1", "day": "2026-12-19"}
    assert gstore.supports_free_design and gstore.free_design_claimed(keys) is False
    assert gstore.claim_free_design(keys, record) is True
    assert gstore.free_design_claimed(["uid_zzz", "mail_bbb"]) is True
    # all or nothing: one key taken refuses the lot and writes none of the others
    assert gstore.claim_free_design(["uid_new", "mail_bbb"], record) is False
    assert gstore.free_design_claimed(["uid_new"]) is False
    # the daily count is per claim (the account's record), not per key
    assert gstore.count_free_designs("ip1", "2026-12-19") == 1
    assert gstore.claim_free_design(["uid_new", "mail_new"], record) is True
    assert gstore.count_free_designs("ip1", "2026-12-19") == 2
    assert gstore.count_free_designs("ip1", "2026-12-20") == 0
    assert gstore.free_design_claimed([]) is False


# ---------------------------------------------------------------------------
# Waking the worker while the customer fills in the form
# ---------------------------------------------------------------------------
def test_wake_worker_queues_one_named_call_per_slot(tasks_settings, monkeypatch):
    fake = FakeTasks()
    monkeypatch.setattr(job_queue.time, "time", lambda: 1_000_000.0)
    assert job_queue.wake_worker(tasks_settings, fake) is True
    parent, task = fake.created[0]
    slot = int(1_000_000 // job_queue.WAKE_EVERY_SECONDS)
    assert task["name"] == f"{parent}/tasks/wake-{slot}"
    assert task["http_request"]["url"] == "https://worker.example.run.app/internal/warm"
    assert task["http_request"]["oidc_token"]["audience"] == "https://worker.example.run.app"

    class Taken(FakeTasks):
        def create_task(self, parent, task):
            raise RuntimeError("409 AlreadyExists")   # someone woke it in this slot
    assert job_queue.wake_worker(tasks_settings, Taken()) is False


def test_warm_endpoint_queues_a_wake_up(tasks_settings, store, monkeypatch):
    calls = []
    monkeypatch.setattr("app.routers.digitize.wake_worker", lambda settings: calls.append(settings) or True)
    with TestClient(app) as c:
        r = c.post("/api/warm")
    assert r.status_code == 202 and r.json() == {"queued": True} and len(calls) == 1


def test_worker_warm_route_runs_one_tiny_engine_job(tasks_settings, tmp_path):
    from tests.conftest import cli_calls

    worker = FastAPI()
    worker.include_router(internal.router)
    with TestClient(worker) as w:
        r = w.post("/internal/warm")
    assert r.status_code == 200 and r.json()["warm"] is True and r.json()["engine"] is True
    assert [c[:2] for c in cli_calls(tmp_path)] == [["document", "open"], ["export", "file"]]


def test_worker_warm_route_answers_even_without_an_engine(tasks_settings, monkeypatch):
    monkeypatch.setenv("CLI_BIN", "/nonexistent/cli")
    config.get_settings.cache_clear()
    worker = FastAPI()
    worker.include_router(internal.router)
    with TestClient(worker) as w:
        r = w.post("/internal/warm")
    assert r.status_code == 200 and r.json()["engine"] is False
