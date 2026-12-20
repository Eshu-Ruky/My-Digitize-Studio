"""Who is calling, and do they own this job or order.

A caller can prove ownership three ways:
* `Authorization: Bearer <token>` for a signed-in user: a Firebase ID token
  (STORE_BACKEND=google) or a Supabase access token;
* `X-Session-Token: <guest token>` from the browser that uploaded;
* `X-Order-Token: <order download_token>` (download endpoint only), which the
  order page receives after the Stripe redirect, so a buyer can download on any
  device. A header, not a query parameter, so it stays out of access logs.
"""
from __future__ import annotations

import hmac
from dataclasses import dataclass

from fastapi import Depends, Header

from .store import Store, get_store


@dataclass(frozen=True)
class Caller:
    user_id: str | None
    session_token: str | None
    email: str | None = None
    email_verified: bool = False

    def owns(self, row: dict) -> bool:
        if self.user_id and row.get("user_id") == self.user_id:
            return True
        token = row.get("session_token")
        return bool(self.session_token and token and hmac.compare_digest(token, self.session_token))


def get_caller(
    authorization: str | None = Header(default=None),
    x_session_token: str | None = Header(default=None),
    store: Store = Depends(get_store),
) -> Caller:
    account = None
    if authorization and authorization.lower().startswith("bearer "):
        account = store.account_for_access_token(authorization[7:].strip())
    token = x_session_token.strip() if x_session_token else None
    if token is not None and not (16 <= len(token) <= 128):
        token = None
    if not account:
        return Caller(user_id=None, session_token=token)
    return Caller(user_id=account["user_id"], session_token=token, email=account.get("email"),
                  email_verified=bool(account.get("email_verified")))
