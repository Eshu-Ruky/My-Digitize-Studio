"""Stripe Checkout, the webhook that marks a job paid, and the order page's data."""
from __future__ import annotations

import hmac
import json
import logging

import stripe
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel

from ..auth import Caller, get_caller
from ..catalog import pricing_table
from ..config import get_settings
from ..pricing import quote
from ..store import Store, get_store, now_iso
from .jobs import owned_job, public_job

router = APIRouter()
log = logging.getLogger(__name__)


class CheckoutRequest(BaseModel):
    job_id: str


def _stripe() -> None:
    key = get_settings().stripe_secret_key
    if not key:
        raise HTTPException(status_code=503, detail="Payments are not configured.")
    stripe.api_key = key


@router.post("/checkout")
def create_checkout(body: CheckoutRequest, caller: Caller = Depends(get_caller),
                    store: Store = Depends(get_store)):
    job = owned_job(body.job_id, caller, store)
    if job["status"] != "preview_ready":
        raise HTTPException(status_code=409, detail="The preview isn't ready yet.")
    if job.get("is_paid"):
        raise HTTPException(status_code=409, detail="This design is already purchased.")
    _stripe()

    # Price again from the table, never from the client.
    q = quote(pricing_table(), width_mm=float(job["target_width_mm"]),
              height_mm=float(job["target_height_mm"]), mode=job["mode"],
              vectorize_upgrade=bool(job.get("vectorize_upgrade")))
    order = store.insert_order({
        "job_id": job["id"],
        "user_id": caller.user_id or job.get("user_id"),
        "session_token": job.get("session_token"),
        "amount_total_cents": q.total_cents,
        "currency": q.currency,
        "line_items": q.line_items(),
        "vectorize_upgrade": bool(job.get("vectorize_upgrade")),
    })

    web = get_settings().web_base_url.rstrip("/")
    metadata = {"job_id": job["id"], "order_id": order["id"]}
    if caller.user_id:
        metadata["user_id"] = caller.user_id
    elif job.get("session_token"):
        metadata["session_token"] = job["session_token"]

    try:
        session = _create_session(q, order, job, metadata, web)
    except stripe.AuthenticationError as exc:
        log.error("Stripe refused the secret key: %s", exc)
        store.update_order(order["id"], {"status": "expired"})
        raise HTTPException(status_code=503, detail=(
            "Payments aren't set up correctly yet (the payment key was refused). "
            "Your design is saved; please try again later.")) from exc
    except stripe.StripeError as exc:
        log.error("Stripe checkout failed: %s", exc)
        store.update_order(order["id"], {"status": "expired"})
        raise HTTPException(status_code=502, detail=(
            "We couldn't open the payment page just now. Your design is saved; "
            "please try again in a minute.")) from exc
    store.update_order(order["id"], {"stripe_session_id": session.id})
    return {"checkout_url": session.url, "order_id": order["id"]}


def _create_session(q, order: dict, job: dict, metadata: dict, web: str):
    return stripe.checkout.Session.create(
        mode="payment",
        line_items=[{
            "quantity": 1,
            "price_data": {"currency": q.currency, "unit_amount": item["amount_cents"],
                           "product_data": {"name": item["name"]}},
        } for item in q.line_items()],
        client_reference_id=order["id"],
        metadata=metadata,
        payment_intent_data={"metadata": metadata},
        # Guest checkout: Stripe asks for the email; no account needed.
        success_url=f"{web}/order/{order['id']}?session_id={{CHECKOUT_SESSION_ID}}",
        cancel_url=f"{web}/preview/{job['id']}?canceled=1",
    )


@router.post("/webhooks/stripe")
async def stripe_webhook(request: Request, store: Store = Depends(get_store)):
    settings = get_settings()
    if not settings.stripe_webhook_secret:
        raise HTTPException(status_code=503, detail="Webhook secret not configured")
    payload = await request.body()
    signature = request.headers.get("stripe-signature", "")
    try:
        stripe.Webhook.construct_event(payload, signature, settings.stripe_webhook_secret)
    except (ValueError, stripe.SignatureVerificationError) as exc:
        raise HTTPException(status_code=400, detail="Invalid signature") from exc
    # Verified: read the event as plain JSON (StripeObject's dict behaviour
    # differs between stripe-python releases).
    event = json.loads(payload)

    etype = event["type"]
    obj = event["data"]["object"]
    if etype in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
        if obj.get("payment_status") == "paid":
            mark_paid(store, obj)
    elif etype == "checkout.session.expired":
        order = store.get_order_by_stripe_session(obj["id"])
        if order and order["status"] == "pending":
            store.update_order(order["id"], {"status": "expired"})
    return {"received": True}


def mark_paid(store: Store, session: dict) -> None:
    """Idempotent: a repeated event for a paid order changes nothing."""
    order = store.get_order_by_stripe_session(session["id"])
    if order is None:
        order_id = (session.get("metadata") or {}).get("order_id") or session.get("client_reference_id")
        order = store.get_order(order_id) if order_id else None
    if order is None:
        log.error("paid checkout %s has no order", session.get("id"))
        return
    if order["status"] == "paid":
        return
    details = session.get("customer_details") or {}
    store.update_order(order["id"], {
        "status": "paid",
        "paid_at": now_iso(),
        "stripe_session_id": session["id"],
        "stripe_payment_intent": session.get("payment_intent"),
        "buyer_email": details.get("email") or session.get("customer_email"),
        "amount_total_cents": session.get("amount_total") or order["amount_total_cents"],
    })
    store.update_job(order["job_id"], {"is_paid": True})


@router.get("/orders/{order_id}")
def get_order(order_id: str, session_id: str | None = Query(default=None),
              caller: Caller = Depends(get_caller), store: Store = Depends(get_store)):
    """Order page data. The Stripe session id in the success URL also proves the
    purchase, so the page works on a phone that never uploaded anything."""
    order = store.get_order(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    by_session = bool(session_id and order.get("stripe_session_id")
                      and hmac.compare_digest(order["stripe_session_id"], session_id))
    if not (caller.owns(order) or by_session):
        raise HTTPException(status_code=404, detail="Order not found")

    job = store.get_job(order["job_id"])
    paid = order["status"] == "paid"
    return {
        "id": order["id"],
        "status": order["status"],
        "amount_total_cents": order["amount_total_cents"],
        "currency": order["currency"],
        "line_items": order.get("line_items") or [],
        "buyer_email": order.get("buyer_email") if paid else None,
        "claimed": bool(order.get("user_id")),
        # a free design (the first one, or any while the testing switch is on):
        # nothing was charged and no receipt was sent
        "free": order.get("kind") in ("free_first_design", "free_testing"),
        "free_testing": order.get("kind") == "free_testing",
        # the download secret only once paid
        "download_token": order.get("download_token") if paid else None,
        "job": public_job(job, store) if job else None,
    }
