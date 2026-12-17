"""Copy FlossBox's accounts, designs, orders and files from Supabase to Google.

Run once in Google Cloud Shell, from the repository root, after
deploy/google/setup.sh:

    pip install -r api/requirements.txt firebase-admin
    python api/scripts/migrate_supabase_to_google.py            # count only
    python api/scripts/migrate_supabase_to_google.py --apply    # copy

It asks for the Supabase secret key (hidden) unless SUPABASE_SECRET_KEY is
set. Running it again overwrites the copies with the Supabase versions, so it
is safe to repeat; Supabase itself is only read.

What carries over:
* Accounts keep their Supabase user id as their Firebase id, so every design
  and order stays attached to its owner. Google accounts reconnect on their
  next Google sign-in. Email/password accounts keep their email but not their
  password (Supabase does not hand password hashes to this key): those
  customers use "Forgot your password?" once.
* Every row of digitize_jobs and orders, same ids and fields.
* Previews and stitch files the rows point to.
"""
from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.google_store import JOBS, ORDERS, _encode  # noqa: E402

PAGE = 500
BUCKET_FIELDS = (("previews", "preview_path"), ("stitch-files", "stitch_file_path"),
                 ("stitch-files", "stitch_bundle_path"))


def supabase_rows(client, table: str) -> list[dict]:
    rows, start = [], 0
    while True:
        batch = client.table(table).select("*").order("created_at").range(start, start + PAGE - 1).execute().data
        rows.extend(batch or [])
        if not batch or len(batch) < PAGE:
            return rows
        start += PAGE


def supabase_users(client) -> list:
    users, page = [], 1
    while True:
        batch = client.auth.admin.list_users(page=page, per_page=PAGE)
        users.extend(batch)
        if len(batch) < PAGE:
            return users
        page += 1


def firebase_user_records(users) -> list:
    from firebase_admin import auth

    records = []
    for u in users:
        providers = []
        for ident in getattr(u, "identities", None) or []:
            if getattr(ident, "provider", None) == "google":
                data = getattr(ident, "identity_data", None) or {}
                sub = data.get("sub") or data.get("provider_id") or getattr(ident, "id", None)
                if sub:
                    providers.append(auth.UserProvider(uid=str(sub), provider_id="google.com",
                                                       email=u.email or data.get("email")))
        records.append(auth.ImportUserRecord(
            uid=str(u.id), email=u.email or None,
            email_verified=bool(getattr(u, "email_confirmed_at", None)),
            provider_data=providers or None))
    return records


def copy_rows(db, collection: str, rows: list[dict]) -> int:
    batch, n = db.batch(), 0
    for row in rows:
        batch.set(db.collection(collection).document(str(row["id"])), _encode(dict(row)))
        n += 1
        if n % 400 == 0:  # Firestore allows 500 writes per batch
            batch.commit()
            batch = db.batch()
    batch.commit()
    return n


def file_keys(jobs: list[dict]) -> list[tuple[str, str]]:
    return [(bucket, job[field]) for job in jobs for bucket, field in BUCKET_FIELDS if job.get(field)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="copy (without it, only count)")
    parser.add_argument("--project", default=os.environ.get("GOOGLE_PROJECT_ID")
                        or os.environ.get("GOOGLE_CLOUD_PROJECT"))
    parser.add_argument("--supabase-url", default=os.environ.get(
        "SUPABASE_URL", "https://qpzfxfmqmfzdugmsizou.supabase.co"))
    args = parser.parse_args()
    if not args.project:
        parser.error("--project (the Firebase project id) is required")

    key = os.environ.get("SUPABASE_SECRET_KEY") or getpass.getpass("Supabase secret key (sb_secret_...): ")
    from supabase import create_client

    sb = create_client(args.supabase_url, key)
    users = supabase_users(sb)
    jobs = supabase_rows(sb, "digitize_jobs")
    orders = supabase_rows(sb, "orders")
    files = file_keys(jobs)
    print(f"Supabase has {len(users)} accounts, {len(jobs)} designs, {len(orders)} orders, {len(files)} files.")
    if not args.apply:
        print("Nothing copied. Run again with --apply to copy.")
        return

    import firebase_admin
    from firebase_admin import auth
    from google.cloud import firestore, storage

    firebase_admin.initialize_app(options={"projectId": args.project})
    records = firebase_user_records(users)
    for i in range(0, len(records), 1000):
        result = auth.import_users(records[i:i + 1000])
        for err in result.errors:
            print(f"  account {records[i + err.index].email}: {err.reason}")
    print(f"Accounts: {len(records)} sent to Firebase Authentication.")

    db = firestore.Client(project=args.project)
    print(f"Designs: {copy_rows(db, JOBS, jobs)} copied. Orders: {copy_rows(db, ORDERS, orders)} copied.")

    gcs = storage.Client(project=args.project)
    targets = {"previews": f"{args.project}-flossbox-previews", "stitch-files": f"{args.project}-flossbox-files"}
    missing = 0
    for bucket, path in files:
        try:
            data = sb.storage.from_(bucket).download(path)
        except Exception as exc:
            missing += 1
            print(f"  could not read {bucket}/{path}: {exc}")
            continue
        content_type = "image/png" if bucket == "previews" else "application/octet-stream"
        gcs.bucket(targets[bucket]).blob(path).upload_from_string(data, content_type=content_type)
    print(f"Files: {len(files) - missing} copied, {missing} missing.")


if __name__ == "__main__":
    main()
