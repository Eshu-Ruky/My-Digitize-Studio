"""The free first design: one finished design for each customer, with no payment.

A signed-in customer claims a design whose preview is ready. The claim writes
an order of 0.00 marked free and unlocks the download; Stripe is never called.
Previews stay free and need no account, as before.

One per customer is enforced when the design is claimed:
* the claim is recorded under the account, the mailbox behind it and the
  browser it came from, in one all-or-nothing write (store.claim_free_design);
* an email-and-password account must have confirmed its address;
* an address is reduced to its base mailbox first (+tags, Gmail dots);
* throwaway mailbox services are refused (data/disposable_domains.txt);
* one internet address gets a few free designs a day at most.
Several real Google accounts in separate browsers still get one each.
"""
from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ..auth import Caller, get_caller
from ..catalog import pricing_table
from ..config import get_settings
from ..store import Store, get_store, now_iso
from .jobs import owned_job

router = APIRouter()
log = logging.getLogger(__name__)

FREE_KIND = "free_first_design"
TESTING_KIND = "free_testing"
GMAIL = ("gmail.com", "googlemail.com")


class FreeOrderRequest(BaseModel):
    job_id: str


def everything_free() -> bool:
    """The testing switch in shared/pricing.json: every design is free for anyone
    signed in, with none of the one-per-customer checks below."""
    return bool(pricing_table().get("everything_free"))


def offer_enabled(store: Store) -> bool:
    if everything_free():
        return True
    return bool(pricing_table().get("first_design_free")) and bool(getattr(store, "supports_free_design", False))


def base_mailbox(email: str) -> str:
    """name+tag@Example.com -> name@example.com; Gmail also ignores dots."""
    local, _, domain = email.strip().lower().rpartition("@")
    local = local.split("+", 1)[0]
    if domain in GMAIL:
        local, domain = local.replace(".", ""), "gmail.com"
    return f"{local}@{domain}"


@lru_cache
def disposable_domains() -> frozenset[str]:
    path = Path(__file__).resolve().parents[1] / "data" / "disposable_domains.txt"
    lines = path.read_text().splitlines() if path.exists() else []
    return frozenset(line.strip().lower() for line in lines if line.strip() and not line.startswith("#"))


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:40]


def _keys(caller: Caller) -> list[str]:
    keys = []
    if caller.user_id:
        keys.append(f"uid_{_sha(caller.user_id)}")
    if caller.email:
        keys.append(f"mail_{_sha(base_mailbox(caller.email))}")
    if caller.session_token:
        keys.append(f"dev_{_sha(caller.session_token)}")
    return keys


def _client_ip(request: Request) -> str:
    # Google's front end appends the address it saw to X-Forwarded-For, so the
    # last entry is the one a caller cannot make up.
    forwarded = request.headers.get("x-forwarded-for", "")
    last = forwarded.split(",")[-1].strip()
    return last or (request.client.host if request.client else "")


@router.get("/me/offer")
def my_offer(caller: Caller = Depends(get_caller), store: Store = Depends(get_store)):
    """What the site should show this visitor: "available" (the free design is
    theirs to claim), "confirm_email" (after they confirm their address),
    "used", or "off". A guest is "available" unless this browser has had one."""
    if everything_free():
        return {"free_design": "available", "everything_free": True}
    if not offer_enabled(store):
        return {"free_design": "off"}
    if store.free_design_claimed(_keys(caller)):
        return {"free_design": "used"}
    if caller.user_id and caller.email and not caller.email_verified:
        return {"free_design": "confirm_email", "email": caller.email}
    return {"free_design": "available"}


@router.post("/free-order")
def claim_free_order(body: FreeOrderRequest, request: Request, caller: Caller = Depends(get_caller),
                     store: Store = Depends(get_store)):
    if not caller.user_id:
        raise HTTPException(status_code=401, detail="Please sign in to download your free design.")
    job = owned_job(body.job_id, caller, store)
    if job.get("is_paid"):
        # a second press, or a design already bought: hand back its order
        order = store.paid_order_for_job(job["id"])
        if order and caller.owns(order):
            return {"order_id": order["id"]}
        raise HTTPException(status_code=409, detail="This design is already yours. Find it in My Files.")
    if job["status"] != "preview_ready":
        raise HTTPException(status_code=409, detail="The preview isn't ready yet.")
    if everything_free():
        return _free_order(job, caller, store, kind=TESTING_KIND, label="Free while we test")
    if not offer_enabled(store):
        raise HTTPException(status_code=409, detail="The free first design isn't on offer right now.")
    if not caller.email:
        raise HTTPException(status_code=403, detail="Your account has no email address, so we can't give it a free design.")
    if not caller.email_verified:
        raise HTTPException(status_code=403, detail=(
            f"Please confirm your email address first. We sent a link to {caller.email}. "
            "Click it, then come back and press the button again."))
    if base_mailbox(caller.email).rpartition("@")[2] in disposable_domains():
        raise HTTPException(status_code=403, detail=(
            "The free design isn't available for temporary email addresses. "
            "Sign in with Google or your regular email address."))

    used = HTTPException(status_code=409, detail=(
        "Your free design has already been used. You can still buy this one."))
    keys = _keys(caller)
    if store.free_design_claimed(keys):
        raise used
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    ip_hash = _sha(_client_ip(request))
    if store.count_free_designs(ip_hash, day) >= get_settings().free_designs_per_ip_per_day:
        log.warning("free design refused: daily limit reached for one address")
        raise HTTPException(status_code=429, detail=(
            "Too many free designs were claimed from this network today. "
            "Please try again tomorrow, or buy this design now."))

    # The order exists before the claim, so a claim can never be left without one.
    order = _insert_free_order(job, caller, store, kind=FREE_KIND, label="Your first design, free")
    record = {"user_id": caller.user_id, "job_id": job["id"], "order_id": order["id"],
              "ip_hash": ip_hash, "day": day}
    if not store.claim_free_design(keys, record):
        store.update_order(order["id"], {"status": "expired"})
        raise used
    return _mark_paid(order, job, caller, store)


def _insert_free_order(job: dict, caller: Caller, store: Store, *, kind: str, label: str) -> dict:
    return store.insert_order({
        "job_id": job["id"],
        "user_id": caller.user_id,
        "session_token": job.get("session_token"),
        "amount_total_cents": 0,
        "currency": job.get("currency") or "usd",
        "line_items": [{"name": label, "amount_cents": 0}],
        "vectorize_upgrade": bool(job.get("vectorize_upgrade")),
        "kind": kind,
    })


def _mark_paid(order: dict, job: dict, caller: Caller, store: Store) -> dict:
    store.update_order(order["id"], {"status": "paid", "paid_at": now_iso(), "buyer_email": caller.email})
    store.update_job(job["id"], {"is_paid": True, "user_id": job.get("user_id") or caller.user_id})
    log.info("free design (%s): job %s", order.get("kind"), job["id"])
    return {"order_id": order["id"]}


def _free_order(job: dict, caller: Caller, store: Store, *, kind: str, label: str) -> dict:
    """A free order with no claim recorded, so the customer's own free first
    design is still theirs once the testing switch is turned off."""
    order = _insert_free_order(job, caller, store, kind=kind, label=label)
    return _mark_paid(order, job, caller, store)
