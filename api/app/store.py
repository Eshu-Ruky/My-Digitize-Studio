"""Database and storage access.

Everything the routers and the digitizer need from Supabase goes through the
`Store` protocol, so tests run against `MemoryStore` and the Supabase client
is created in one place. The service-role key bypasses RLS: never expose this
client's results to a caller without an ownership check (app/auth.py).
"""
from __future__ import annotations

import copy
import uuid
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any, Protocol

from .config import get_settings

PREVIEWS_BUCKET = "previews"
STITCH_BUCKET = "stitch-files"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Store(Protocol):
    # rows
    def insert_job(self, row: dict) -> dict: ...
    def get_job(self, job_id: str) -> dict | None: ...
    def update_job(self, job_id: str, fields: dict) -> dict: ...
    def fail_stale_jobs(self) -> int: ...
    def insert_order(self, row: dict) -> dict: ...
    def get_order(self, order_id: str) -> dict | None: ...
    def get_order_by_stripe_session(self, stripe_session_id: str) -> dict | None: ...
    def update_order(self, order_id: str, fields: dict) -> dict: ...
    def paid_order_for_job(self, job_id: str) -> dict | None: ...
    # storage
    def upload(self, bucket: str, path: str, data: bytes, content_type: str) -> None: ...
    def public_url(self, bucket: str, path: str) -> str: ...
    def signed_url(self, bucket: str, path: str, seconds: int, download_name: str | None = None) -> str: ...
    # auth
    def user_id_for_access_token(self, token: str) -> str | None: ...


class SupabaseStore:
    def __init__(self, url: str, service_key: str):
        from supabase import create_client  # imported here so tests need no network client

        self.client = create_client(url, service_key)

    # -- rows ---------------------------------------------------------------
    def _one(self, resp) -> dict | None:
        data = resp.data
        if isinstance(data, list):
            return data[0] if data else None
        return data

    def insert_job(self, row: dict) -> dict:
        return self._one(self.client.table("digitize_jobs").insert(row).execute())

    def get_job(self, job_id: str) -> dict | None:
        return self._one(self.client.table("digitize_jobs").select("*").eq("id", job_id).limit(1).execute())

    def update_job(self, job_id: str, fields: dict) -> dict:
        return self._one(self.client.table("digitize_jobs").update(fields).eq("id", job_id).execute())

    def fail_stale_jobs(self) -> int:
        resp = (self.client.table("digitize_jobs")
                .update({"status": "failed",
                         "error_message": "Processing was interrupted. Please upload your artwork again."})
                .in_("status", ["queued", "processing"]).execute())
        return len(resp.data or [])

    def insert_order(self, row: dict) -> dict:
        return self._one(self.client.table("orders").insert(row).execute())

    def get_order(self, order_id: str) -> dict | None:
        return self._one(self.client.table("orders").select("*").eq("id", order_id).limit(1).execute())

    def get_order_by_stripe_session(self, stripe_session_id: str) -> dict | None:
        return self._one(self.client.table("orders").select("*")
                         .eq("stripe_session_id", stripe_session_id).limit(1).execute())

    def update_order(self, order_id: str, fields: dict) -> dict:
        return self._one(self.client.table("orders").update(fields).eq("id", order_id).execute())

    def paid_order_for_job(self, job_id: str) -> dict | None:
        return self._one(self.client.table("orders").select("*").eq("job_id", job_id)
                         .eq("status", "paid").limit(1).execute())

    # -- storage ------------------------------------------------------------
    def upload(self, bucket: str, path: str, data: bytes, content_type: str) -> None:
        self.client.storage.from_(bucket).upload(
            path, data, {"content-type": content_type, "upsert": "true"})

    def public_url(self, bucket: str, path: str) -> str:
        return self.client.storage.from_(bucket).get_public_url(path)

    def signed_url(self, bucket: str, path: str, seconds: int, download_name: str | None = None) -> str:
        options = {"download": download_name} if download_name else None
        resp = self.client.storage.from_(bucket).create_signed_url(path, seconds, options)
        # supabase-py has used both spellings across releases
        return resp.get("signedURL") or resp.get("signedUrl") or resp["signed_url"]

    # -- auth ---------------------------------------------------------------
    def user_id_for_access_token(self, token: str) -> str | None:
        try:
            resp = self.client.auth.get_user(token)
        except Exception:
            return None
        user = getattr(resp, "user", None)
        return str(user.id) if user else None


class MemoryStore:
    """In-memory Store for tests and local UI work without Supabase."""

    def __init__(self):
        self.jobs: dict[str, dict] = {}
        self.orders: dict[str, dict] = {}
        self.objects: dict[tuple[str, str], tuple[bytes, str]] = {}
        self.tokens: dict[str, str] = {}  # access token -> user id

    def insert_job(self, row: dict) -> dict:
        row = {"id": str(uuid.uuid4()), "created_at": now_iso(), "status": "queued",
               "is_paid": False, "pipeline_log": [], "color_overrides": {}, **row}
        self.jobs[row["id"]] = row
        return copy.deepcopy(row)

    def get_job(self, job_id: str) -> dict | None:
        row = self.jobs.get(job_id)
        return copy.deepcopy(row) if row else None

    def update_job(self, job_id: str, fields: dict) -> dict:
        self.jobs[job_id].update(copy.deepcopy(fields))
        return copy.deepcopy(self.jobs[job_id])

    def fail_stale_jobs(self) -> int:
        n = 0
        for row in self.jobs.values():
            if row["status"] in ("queued", "processing"):
                row["status"] = "failed"
                n += 1
        return n

    def insert_order(self, row: dict) -> dict:
        row = {"id": str(uuid.uuid4()), "created_at": now_iso(), "status": "pending",
               "download_token": uuid.uuid4().hex, **row}
        self.orders[row["id"]] = row
        return copy.deepcopy(row)

    def get_order(self, order_id: str) -> dict | None:
        row = self.orders.get(order_id)
        return copy.deepcopy(row) if row else None

    def get_order_by_stripe_session(self, stripe_session_id: str) -> dict | None:
        for row in self.orders.values():
            if row.get("stripe_session_id") == stripe_session_id:
                return copy.deepcopy(row)
        return None

    def update_order(self, order_id: str, fields: dict) -> dict:
        self.orders[order_id].update(copy.deepcopy(fields))
        return copy.deepcopy(self.orders[order_id])

    def paid_order_for_job(self, job_id: str) -> dict | None:
        for row in self.orders.values():
            if row["job_id"] == job_id and row["status"] == "paid":
                return copy.deepcopy(row)
        return None

    def upload(self, bucket: str, path: str, data: bytes, content_type: str) -> None:
        self.objects[(bucket, path)] = (data, content_type)

    def public_url(self, bucket: str, path: str) -> str:
        return f"memory://{bucket}/{path}"

    def signed_url(self, bucket: str, path: str, seconds: int, download_name: str | None = None) -> str:
        if (bucket, path) not in self.objects:
            raise FileNotFoundError(path)
        return f"memory://{bucket}/{path}?signed={seconds}"

    def user_id_for_access_token(self, token: str) -> str | None:
        return self.tokens.get(token)


_override: Any = None


def set_store(store: Any) -> None:
    """Tests install a MemoryStore here."""
    global _override
    _override = store


@lru_cache
def _supabase_store() -> SupabaseStore:
    s = get_settings()
    if not s.supabase_url or not s.supabase_service_role_key:
        raise RuntimeError("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set")
    return SupabaseStore(s.supabase_url, s.supabase_service_role_key)


def get_store() -> Store:
    return _override if _override is not None else _supabase_store()
