"""Store on Google: Firestore rows, Cloud Storage files, Firebase sign-in.

Used when STORE_BACKEND=google. Firestore holds two collections with the same
fields as the Supabase tables (`digitize_jobs`, `orders`), keyed by a UUID.
Firestore security rules deny every client (firebase/firestore.rules): only
this API reads and writes, with the Cloud Run service account.

Differences from Postgres that this module hides:
* JSON columns (text_params, stitch_metadata, ...) are stored as JSON text.
  Firestore refuses lists inside lists, which stitch metadata can contain,
  and a document must stay under 1 MiB, so the pipeline log is trimmed.
* Column defaults (status, created_at, download_token, ...) are set here.
* Timestamps are UTC ISO strings, as the Supabase rows return them, so they
  sort correctly as text.
"""
from __future__ import annotations

import json
import logging
import secrets
import threading
import time
import uuid
from datetime import timedelta
from typing import Any

from .config import Settings
from .store import PREVIEWS_BUCKET, STITCH_BUCKET, now_iso

log = logging.getLogger(__name__)

JOBS = "digitize_jobs"
ORDERS = "orders"
# One document per key that has had its free first design: the account, the
# mailbox behind it and the browser it was claimed from (routers/free.py).
FREE_CLAIMS = "free_claims"

# Stored as JSON text (see module docstring).
JSON_FIELDS = ("color_overrides", "text_params", "stitch_metadata", "pipeline_log", "line_items")
MAX_JSON_CHARS = 300_000

JOB_DEFAULTS: dict[str, Any] = {
    "status": "queued", "error_message": None, "pipeline_log": [], "color_overrides": {},
    "user_id": None, "session_token": None, "artwork_filename": None, "artwork_kind": None,
    "text_params": None, "text_svg": None, "custom_font_filename": None,
    "vectorize_upgrade": False, "stitch_metadata": None, "preview_path": None,
    "stitch_file_path": None, "stitch_bundle_path": None, "price_base_cents": None,
    "price_puff_cents": 0, "price_vectorize_cents": 0, "price_total_cents": None,
    "currency": "usd", "is_paid": False,
}
ORDER_DEFAULTS: dict[str, Any] = {
    "status": "pending", "paid_at": None, "user_id": None, "session_token": None,
    "stripe_session_id": None, "stripe_payment_intent": None, "buyer_email": None,
    "currency": "usd", "line_items": [], "vectorize_upgrade": False, "kind": None,
}

CLOUD_PLATFORM_SCOPE = "https://www.googleapis.com/auth/cloud-platform"
FIREBASE_CERTS_URL = ("https://www.googleapis.com/robot/v1/metadata/x509/"
                      "securetoken@system.gserviceaccount.com")


def _encode(fields: dict) -> dict:
    out = dict(fields)
    for key in JSON_FIELDS:
        if key in out and out[key] is not None:
            value = out[key]
            text = json.dumps(value, separators=(",", ":"), default=str)
            if key == "pipeline_log" and isinstance(value, list):
                # keep the newest steps
                while len(text) > MAX_JSON_CHARS and len(value) > 1:
                    value = value[1:]
                    text = json.dumps([{"note": "earlier steps trimmed"}] + value,
                                      separators=(",", ":"), default=str)
            out[key] = text[:MAX_JSON_CHARS] if key != "pipeline_log" else text
    return out


def _decode(data: dict | None) -> dict | None:
    if data is None:
        return None
    out = dict(data)
    for key in JSON_FIELDS:
        if isinstance(out.get(key), str):
            try:
                out[key] = json.loads(out[key])
            except json.JSONDecodeError:
                pass
    return out


class FirebaseTokenVerifier:
    """Checks Firebase ID tokens (the browser's sign-in proof) without the
    firebase-admin package: Google's public certificates, cached for an hour."""

    def __init__(self, project_id: str):
        self.project_id = project_id
        self._certs: dict[str, str] = {}
        self._fetched = 0.0
        self._lock = threading.Lock()

    def _certificates(self) -> dict[str, str]:
        with self._lock:
            if not self._certs or time.time() - self._fetched > 3600:
                import requests

                resp = requests.get(FIREBASE_CERTS_URL, timeout=10)
                resp.raise_for_status()
                self._certs = resp.json()
                self._fetched = time.time()
            return self._certs

    def claims(self, token: str) -> dict | None:
        """The checked contents of a sign-in proof, or None if it is not ours."""
        from google.auth import jwt

        if not token or not self.project_id:
            return None
        try:
            claims = jwt.decode(token, certs=self._certificates(), audience=self.project_id,
                                clock_skew_in_seconds=10)
        except Exception:
            return None
        if claims.get("iss") != f"https://securetoken.google.com/{self.project_id}":
            return None
        return claims if claims.get("sub") else None

    def user_id(self, token: str) -> str | None:
        claims = self.claims(token)
        return str(claims["sub"]) if claims else None

    def account(self, token: str) -> dict | None:
        claims = self.claims(token)
        if not claims:
            return None
        return {"user_id": str(claims["sub"]), "email": claims.get("email"),
                "email_verified": bool(claims.get("email_verified"))}


class GoogleStore:
    def __init__(self, *, project_id: str, previews_bucket: str, files_bucket: str,
                 signing_account: str = "", firestore_client=None, storage_client=None,
                 verifier: FirebaseTokenVerifier | None = None):
        if firestore_client is None:
            from google.cloud import firestore

            firestore_client = firestore.Client(project=project_id)
        if storage_client is None:
            from google.cloud import storage

            storage_client = storage.Client(project=project_id)
        self.db = firestore_client
        self.gcs = storage_client
        self.buckets = {PREVIEWS_BUCKET: previews_bucket, STITCH_BUCKET: files_bucket}
        self.signing_account = signing_account
        self.verifier = verifier or FirebaseTokenVerifier(project_id)
        self._signer = None  # credentials for signing download links, made on first use
        self._signer_lock = threading.Lock()

    @classmethod
    def from_settings(cls, s: Settings) -> "GoogleStore":
        missing = [name for name, value in (("GOOGLE_PROJECT_ID", s.google_project_id),
                                            ("GCS_PREVIEWS_BUCKET", s.gcs_previews_bucket),
                                            ("GCS_FILES_BUCKET", s.gcs_files_bucket)) if not value]
        if missing:
            raise RuntimeError(f"{', '.join(missing)} must be set when STORE_BACKEND=google")
        return cls(project_id=s.google_project_id, previews_bucket=s.gcs_previews_bucket,
                   files_bucket=s.gcs_files_bucket, signing_account=s.gcs_signing_service_account)

    # -- rows ---------------------------------------------------------------
    def _insert(self, collection: str, defaults: dict, row: dict) -> dict:
        now = now_iso()
        doc_id = str(uuid.uuid4())
        data = {**defaults, **row, "id": doc_id, "created_at": now, "updated_at": now}
        self.db.collection(collection).document(doc_id).set(_encode(data))
        return _decode(_encode(data))

    def _get(self, collection: str, doc_id: str) -> dict | None:
        if not doc_id:
            return None
        snap = self.db.collection(collection).document(str(doc_id)).get()
        return _decode(snap.to_dict()) if snap.exists else None

    def _update(self, collection: str, doc_id: str, fields: dict) -> dict:
        ref = self.db.collection(collection).document(str(doc_id))
        ref.update(_encode({**fields, "updated_at": now_iso()}))
        return _decode(ref.get().to_dict())

    def _first(self, query) -> dict | None:
        for snap in query.limit(1).stream():
            return _decode(snap.to_dict())
        return None

    def insert_job(self, row: dict) -> dict:
        return self._insert(JOBS, JOB_DEFAULTS, row)

    def get_job(self, job_id: str) -> dict | None:
        return self._get(JOBS, job_id)

    def update_job(self, job_id: str, fields: dict) -> dict:
        return self._update(JOBS, job_id, fields)

    def fail_stale_jobs(self) -> int:
        from google.cloud.firestore_v1.base_query import FieldFilter

        n = 0
        query = self.db.collection(JOBS).where(filter=FieldFilter("status", "in", ["queued", "processing"]))
        for snap in query.stream():
            snap.reference.update({
                "status": "failed", "updated_at": now_iso(),
                "error_message": "Processing was interrupted. Please upload your artwork again."})
            n += 1
        return n

    def insert_order(self, row: dict) -> dict:
        return self._insert(ORDERS, ORDER_DEFAULTS,
                            {"download_token": secrets.token_hex(24), **row})

    def get_order(self, order_id: str) -> dict | None:
        return self._get(ORDERS, order_id)

    def get_order_by_stripe_session(self, stripe_session_id: str) -> dict | None:
        from google.cloud.firestore_v1.base_query import FieldFilter

        return self._first(self.db.collection(ORDERS)
                           .where(filter=FieldFilter("stripe_session_id", "==", stripe_session_id)))

    def update_order(self, order_id: str, fields: dict) -> dict:
        return self._update(ORDERS, order_id, fields)

    def paid_order_for_job(self, job_id: str) -> dict | None:
        from google.cloud.firestore_v1.base_query import FieldFilter

        return self._first(self.db.collection(ORDERS)
                           .where(filter=FieldFilter("job_id", "==", job_id))
                           .where(filter=FieldFilter("status", "==", "paid")))

    def list_jobs_for_user(self, user_id: str, limit: int = 100) -> list[dict]:
        from google.cloud import firestore
        from google.cloud.firestore_v1.base_query import FieldFilter

        # needs the (user_id, created_at desc) index in firebase/firestore.indexes.json
        query = (self.db.collection(JOBS).where(filter=FieldFilter("user_id", "==", user_id))
                 .order_by("created_at", direction=firestore.Query.DESCENDING).limit(limit))
        return [_decode(s.to_dict()) for s in query.stream()]

    def claim_guest_session(self, user_id: str, session_token: str) -> tuple[int, int]:
        from google.cloud.firestore_v1.base_query import FieldFilter

        counts = []
        for collection in (JOBS, ORDERS):
            n = 0
            query = self.db.collection(collection).where(
                filter=FieldFilter("session_token", "==", session_token))
            for snap in query.stream():
                if snap.to_dict().get("user_id"):
                    continue  # already someone's: never moved
                snap.reference.update({"user_id": user_id, "updated_at": now_iso()})
                n += 1
            counts.append(n)
        return counts[0], counts[1]

    # -- storage ------------------------------------------------------------
    def _blob(self, bucket: str, path: str):
        return self.gcs.bucket(self.buckets.get(bucket, bucket)).blob(path)

    def upload(self, bucket: str, path: str, data: bytes, content_type: str) -> None:
        self._blob(bucket, path).upload_from_string(data, content_type=content_type)

    def public_url(self, bucket: str, path: str) -> str:
        return f"https://storage.googleapis.com/{self.buckets.get(bucket, bucket)}/{path}"

    def signed_url(self, bucket: str, path: str, seconds: int, download_name: str | None = None) -> str:
        blob = self._blob(bucket, path)
        kwargs: dict[str, Any] = {"version": "v4", "expiration": timedelta(seconds=seconds), "method": "GET"}
        if download_name:
            kwargs["response_disposition"] = f'attachment; filename="{download_name}"'
        credentials = getattr(self.gcs, "_credentials", None)
        if credentials is not None and not hasattr(credentials, "sign_bytes"):
            # Cloud Run credentials hold no private key: sign through the IAM
            # API as the service account (needs Service Account Token Creator
            # on itself; deploy/google/setup.sh grants it). The storage
            # client's own token is limited to storage scopes, which the IAM
            # API refuses (ACCESS_TOKEN_SCOPE_INSUFFICIENT), so the signing
            # call gets its own cloud-platform token.
            signer = self._signing_credentials()
            kwargs["service_account_email"] = (self.signing_account
                                               or getattr(signer, "service_account_email", None)
                                               or getattr(credentials, "service_account_email", None))
            kwargs["access_token"] = signer.token
        return blob.generate_signed_url(**kwargs)

    def _signing_credentials(self):
        """A token the IAM signBlob API accepts, refreshed when it runs out."""
        from google.auth.transport.requests import Request

        with self._signer_lock:
            if self._signer is None:
                import google.auth

                self._signer, _ = google.auth.default(scopes=[CLOUD_PLATFORM_SCOPE])
            if not self._signer.valid:
                self._signer.refresh(Request())
            return self._signer

    def download(self, bucket: str, path: str) -> bytes:
        return self._blob(bucket, path).download_as_bytes()

    # -- auth ---------------------------------------------------------------
    def user_id_for_access_token(self, token: str) -> str | None:
        return self.verifier.user_id(token)

    def account_for_access_token(self, token: str) -> dict | None:
        account = getattr(self.verifier, "account", None)
        if account is not None:
            return account(token)
        user_id = self.verifier.user_id(token)
        return {"user_id": user_id, "email": None, "email_verified": False} if user_id else None

    # -- the free first design ------------------------------------------------
    supports_free_design = True

    def claim_free_design(self, keys: list[str], record: dict) -> bool:
        from google.api_core import exceptions

        # create() refuses a document that exists, and a batch is all or
        # nothing: two requests at once cannot both get a free design.
        batch = self.db.batch()
        now = now_iso()
        for key in keys:
            batch.create(self.db.collection(FREE_CLAIMS).document(key),
                         {**record, "key": key, "kind": key.split("_", 1)[0], "created_at": now})
        try:
            batch.commit()
        except (exceptions.Conflict, exceptions.FailedPrecondition):
            return False
        return True

    def free_design_claimed(self, keys: list[str]) -> bool:
        refs = [self.db.collection(FREE_CLAIMS).document(key) for key in keys]
        return any(snap.exists for snap in self.db.get_all(refs)) if refs else False

    def count_free_designs(self, ip_hash: str, day: str) -> int:
        from google.cloud.firestore_v1.base_query import FieldFilter

        # equality filters only, so no composite index is needed
        query = (self.db.collection(FREE_CLAIMS)
                 .where(filter=FieldFilter("kind", "==", "uid"))
                 .where(filter=FieldFilter("ip_hash", "==", ip_hash))
                 .where(filter=FieldFilter("day", "==", day)).limit(50))
        return sum(1 for _ in query.stream())
