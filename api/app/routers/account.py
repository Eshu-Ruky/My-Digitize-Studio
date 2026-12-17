"""Signed-in customers: their saved designs, and claiming guest designs.

Both were read and written straight from the browser while sign-in was on
Supabase (row-level security and the claim_guest_session SQL function). They
go through the API now, so the database can deny every client.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ..auth import Caller, get_caller
from ..store import Store, get_store
from .jobs import public_job

router = APIRouter()


def _signed_in(caller: Caller) -> str:
    if not caller.user_id:
        raise HTTPException(status_code=401, detail="Please sign in.")
    return caller.user_id


@router.get("/me/jobs")
def my_jobs(caller: Caller = Depends(get_caller), store: Store = Depends(get_store)):
    user_id = _signed_in(caller)
    return {"jobs": [public_job(j, store) for j in store.list_jobs_for_user(user_id, limit=100)]}


@router.post("/claim")
def claim(caller: Caller = Depends(get_caller), store: Store = Depends(get_store)):
    """Attach this browser's guest jobs and orders (X-Session-Token) to the
    signed-in account. Rows another account already owns are never moved."""
    user_id = _signed_in(caller)
    if not caller.session_token:
        return {"claimed_jobs": 0, "claimed_orders": 0}
    jobs, orders = store.claim_guest_session(user_id, caller.session_token)
    return {"claimed_jobs": jobs, "claimed_orders": orders}
