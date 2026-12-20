"""Database and storage access.

Everything the routers and the digitizer need from the database, file
storage and sign-in goes through the `Store` protocol. Three implementations:
`SupabaseStore` (the original setup), `GoogleStore` (Firestore, Cloud Storage
and Firebase Authentication, in google_store.py) and `MemoryStore` for tests.
Both real stores use admin credentials that bypass client-side rules: never
expose their results to a caller without an ownership check (app/auth.py).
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
    def list_jobs_for_user(self, user_id: str, limit: int = 100) -> list[dict]: ...
    def claim_guest_session(self, user_id: str, session_token: str) -> tuple[int, int]:
        """Give unowned jobs and orders with this guest token to the user.
        Returns (jobs, orders) claimed. Never moves another user's rows."""
        ...
    # storage
    def upload(self, bucket: str, path: str, data: bytes, content_type: str) -> None: ...
    def public_url(self, bucket: str, path: str) -> str: ...
    def signed_url(self, bucket: str, path: str, seconds: int, download_name: str | None = None) -> str: ...
    def download(self, bucket: str, path: str) -> bytes: ...
    # auth
    def user_id_for_access_token(self, token: str) -> str | None: ...
    def account_for_access_token(self, token: str) -> dict | None:
        """Who the sign-in proof belongs to: user_id, email, email_verified."""
        ...
    # the free first design (routers/free.py). False here = this store cannot
    # record claims, so the offer is off.
    supports_free_design: bool
    def claim_free_design(self, keys: list[str], record: dict) -> bool:
        """Record one free design under every key, all or nothing. False if
        any key already has one. Two calls at once can never both win. Each
        record's "kind" is its key's prefix (uid, mail, dev)."""
        ...
    def free_design_claimed(self, keys: list[str]) -> bool: ...
    def count_free_designs(self, ip_hash: str, day: str) -> int: ...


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

    def list_jobs_for_user(self, user_id: str, limit: int = 100) -> list[dict]:
        resp = (self.client.table("digitize_jobs").select("*").eq("user_id", user_id)
                .order("created_at", desc=True).limit(limit).execute())
        return list(resp.data or [])

    def claim_guest_session(self, user_id: str, session_token: str) -> tuple[int, int]:
        jobs = (self.client.table("digitize_jobs").update({"user_id": user_id})
                .eq("session_token", session_token).is_("user_id", "null").execute())
        orders = (self.client.table("orders").update({"user_id": user_id})
                  .eq("session_token", session_token).is_("user_id", "null").execute())
        return len(jobs.data or []), len(orders.data or [])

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

    def download(self, bucket: str, path: str) -> bytes:
        return self.client.storage.from_(bucket).download(path)

    # -- auth ---------------------------------------------------------------
    def user_id_for_access_token(self, token: str) -> str | None:
        try:
            resp = self.client.auth.get_user(token)
        except Exception:
            return None
        user = getattr(resp, "user", None)
        return str(user.id) if user else None

    def account_for_access_token(self, token: str) -> dict | None:
        try:
            user = getattr(self.client.auth.get_user(token), "user", None)
        except Exception:
            return None
        if not user:
            return None
        return {"user_id": str(user.id), "email": getattr(user, "email", None),
                "email_verified": bool(getattr(user, "email_confirmed_at", None))}

    # The free first design is recorded in Firestore only. Supabase is the old
    # setup, kept as a backup: the offer is off there.
    supports_free_design = False

    def claim_free_design(self, keys: list[str], record: dict) -> bool:
        return False

    def free_design_claimed(self, keys: list[str]) -> bool:
        return True

    def count_free_designs(self, ip_hash: str, day: str) -> int:
        return 0


class MemoryStore:
    """In-memory Store for tests and local UI work without Supabase."""

    def __init__(self):
        self.jobs: dict[str, dict] = {}
        self.orders: dict[str, dict] = {}
        self.objects: dict[tuple[str, str], tuple[bytes, str]] = {}
        self.tokens: dict[str, str] = {}  # access token -> user id
        self.accounts: dict[str, dict] = {}  # user id -> {"email", "email_verified"}
        self.free_claims: dict[str, dict] = {}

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

    def list_jobs_for_user(self, user_id: str, limit: int = 100) -> list[dict]:
        rows = [r for r in self.jobs.values() if r.get("user_id") == user_id]
        rows.sort(key=lambda r: r["created_at"], reverse=True)
        return copy.deepcopy(rows[:limit])

    def claim_guest_session(self, user_id: str, session_token: str) -> tuple[int, int]:
        counts = []
        for table in (self.jobs, self.orders):
            n = 0
            for row in table.values():
                if row.get("session_token") == session_token and not row.get("user_id"):
                    row["user_id"] = user_id
                    n += 1
            counts.append(n)
        return counts[0], counts[1]

    def upload(self, bucket: str, path: str, data: bytes, content_type: str) -> None:
        self.objects[(bucket, path)] = (data, content_type)

    def download(self, bucket: str, path: str) -> bytes:
        if (bucket, path) not in self.objects:
            raise FileNotFoundError(path)
        return self.objects[(bucket, path)][0]

    def public_url(self, bucket: str, path: str) -> str:
        return f"memory://{bucket}/{path}"

    def signed_url(self, bucket: str, path: str, seconds: int, download_name: str | None = None) -> str:
        if (bucket, path) not in self.objects:
            raise FileNotFoundError(path)
        return f"memory://{bucket}/{path}?signed={seconds}"

    def user_id_for_access_token(self, token: str) -> str | None:
        return self.tokens.get(token)

    def account_for_access_token(self, token: str) -> dict | None:
        user_id = self.tokens.get(token)
        if not user_id:
            return None
        return {"user_id": user_id, "email": f"{user_id}@example.com", "email_verified": True,
                **self.accounts.get(user_id, {})}

    supports_free_design = True

    def claim_free_design(self, keys: list[str], record: dict) -> bool:
        if any(k in self.free_claims for k in keys):
            return False
        for k in keys:
            self.free_claims[k] = {**record, "key": k, "kind": k.split("_", 1)[0], "created_at": now_iso()}
        return True

    def free_design_claimed(self, keys: list[str]) -> bool:
        return any(k in self.free_claims for k in keys)

    def count_free_designs(self, ip_hash: str, day: str) -> int:
        return sum(1 for k, r in self.free_claims.items()
                   if k.startswith("uid_") and r.get("ip_hash") == ip_hash and r.get("day") == day)


_override: Any = None


def set_store(store: Any) -> None:
    """Tests install a MemoryStore here."""
    global _override
    _override = store


@lru_cache
def _supabase_store() -> SupabaseStore:
    s = get_settings()
    if not s.supabase_url or not s.supabase_admin_key:
        raise RuntimeError("SUPABASE_URL and SUPABASE_SECRET_KEY must be set")
    return SupabaseStore(s.supabase_url, s.supabase_admin_key)


@lru_cache
def _google_store():
    from .google_store import GoogleStore  # Google client libraries load only when used

    return GoogleStore.from_settings(get_settings())


def get_store() -> Store:
    if _override is not None:
        return _override
    if get_settings().store_backend == "google":
        return _google_store()
    return _supabase_store()
