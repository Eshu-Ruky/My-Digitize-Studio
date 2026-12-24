"""The free first design: one per customer, no payment page."""
import pytest
from fastapi.testclient import TestClient

from app import catalog
from app.main import app
from app.routers.free import base_mailbox
from tests.test_flow import TOKEN, H, upload


@pytest.fixture
def client(settings, store):
    with TestClient(app) as c:
        yield c


def signed_in(store, user="user-1", token="tok-1", **account):
    store.tokens[token] = user
    if account:
        store.accounts[user] = account
    return {"Authorization": f"Bearer {token}"}


def test_guest_previews_then_signs_in_and_downloads_free(client, store):
    job_id = upload(client).json()["job_id"]
    assert client.get("/api/me/offer", headers=H()).json() == {"free_design": "available"}
    # a guest cannot claim: sign-in is asked for at the download
    assert client.post("/api/free-order", json={"job_id": job_id}, headers=H()).status_code == 401
    assert client.get(f"/api/jobs/{job_id}/download", headers=H()).status_code == 402

    auth = {**H(), **signed_in(store)}
    client.post("/api/claim", headers=auth)  # what the site does at sign-in
    r = client.post("/api/free-order", json={"job_id": job_id}, headers=auth)
    assert r.status_code == 200, r.text
    order_id = r.json()["order_id"]

    order = client.get(f"/api/orders/{order_id}", headers=signed_in(store)).json()
    assert order["status"] == "paid" and order["free"] is True and order["amount_total_cents"] == 0
    assert store.orders[order_id].get("stripe_session_id") is None  # Stripe was never called
    # the files download from any device the customer signs in on
    r = client.get(f"/api/jobs/{job_id}/download", headers=signed_in(store))
    assert r.status_code == 200 and r.json()["filename"] == "design.dst"
    assert client.get("/api/me/offer", headers=signed_in(store)).json() == {"free_design": "used"}

    # pressing the button again hands back the same order, not a second one
    again = client.post("/api/free-order", json={"job_id": job_id}, headers=auth)
    assert again.json() == {"order_id": order_id} and len(store.orders) == 1


def test_only_one_free_design_per_account_and_the_second_can_be_bought(client, store, monkeypatch):
    auth = signed_in(store)
    first = client.post("/api/digitize", headers=auth, **_form()).json()["job_id"]
    second = client.post("/api/digitize", headers=auth, **_form()).json()["job_id"]
    assert client.post("/api/free-order", json={"job_id": first}, headers=auth).status_code == 200
    r = client.post("/api/free-order", json={"job_id": second}, headers=auth)
    assert r.status_code == 409 and "already been used" in r.json()["detail"]
    assert store.jobs[second]["is_paid"] is False
    assert [o["status"] for o in store.orders.values()] == ["paid"]  # no stray order left pending

    import stripe

    class Session:
        id, url = "cs_test_1", "https://stripe.test/pay"

    monkeypatch.setattr(stripe.checkout.Session, "create", lambda **kw: Session())
    r = client.post("/api/checkout", json={"job_id": second}, headers=auth)
    assert r.status_code == 200 and r.json()["checkout_url"] == "https://stripe.test/pay"


def _form():
    from tests.test_flow import SVG
    return {"data": {"mode": "standard", "output_format": "dst", "target_width_mm": "100",
                     "target_height_mm": "80"},
            "files": {"artwork": ("logo.svg", SVG, "image/svg+xml")}}


def test_an_unconfirmed_email_must_be_confirmed_first(client, store):
    auth = signed_in(store, email="new@shop.example", email_verified=False)
    job_id = client.post("/api/digitize", headers=auth, **_form()).json()["job_id"]
    assert client.get("/api/me/offer", headers=auth).json() == {"free_design": "confirm_email",
                                                                "email": "new@shop.example"}
    r = client.post("/api/free-order", json={"job_id": job_id}, headers=auth)
    assert r.status_code == 403 and "confirm your email" in r.json()["detail"]
    assert not store.free_claims and not store.orders
    store.accounts["user-1"]["email_verified"] = True
    assert client.post("/api/free-order", json={"job_id": job_id}, headers=auth).status_code == 200


def test_the_same_mailbox_spelled_another_way_is_the_same_customer(client, store):
    assert base_mailbox("Jo.Smith+shop@GoogleMail.com") == "josmith@gmail.com"
    assert base_mailbox("jo.smith+x@shop.example") == "jo.smith@shop.example"
    a = signed_in(store, "user-a", "tok-a", email="jo.smith@gmail.com", email_verified=True)
    b = signed_in(store, "user-b", "tok-b", email="josmith+2@gmail.com", email_verified=True)
    job_a = client.post("/api/digitize", headers=a, **_form()).json()["job_id"]
    job_b = client.post("/api/digitize", headers=b, **_form()).json()["job_id"]
    assert client.post("/api/free-order", json={"job_id": job_a}, headers=a).status_code == 200
    assert client.get("/api/me/offer", headers=b).json() == {"free_design": "used"}
    assert client.post("/api/free-order", json={"job_id": job_b}, headers=b).status_code == 409


def test_throwaway_mailboxes_and_a_second_account_in_one_browser_are_refused(client, store):
    temp = signed_in(store, "user-t", "tok-t", email="x@mailinator.com", email_verified=True)
    job_t = client.post("/api/digitize", headers=temp, **_form()).json()["job_id"]
    r = client.post("/api/free-order", json={"job_id": job_t}, headers=temp)
    assert r.status_code == 403 and "temporary email" in r.json()["detail"]

    one = {**H(), **signed_in(store, "user-1", "tok-1")}
    two = {**H(), **signed_in(store, "user-2", "tok-2")}
    job_1 = client.post("/api/digitize", headers=one, **_form()).json()["job_id"]
    job_2 = client.post("/api/digitize", headers=two, **_form()).json()["job_id"]
    assert client.post("/api/free-order", json={"job_id": job_1}, headers=one).status_code == 200
    # same browser (same guest token), different account
    assert client.post("/api/free-order", json={"job_id": job_2}, headers=two).status_code == 409
    assert client.get("/api/me/offer", headers=H()).json() == {"free_design": "used"}


def test_one_address_gets_a_few_free_designs_a_day(client, store, settings):
    for n in range(settings.free_designs_per_ip_per_day + 1):
        auth = signed_in(store, f"user-{n}", f"tok-{n}")
        job_id = client.post("/api/digitize", headers=auth, **_form()).json()["job_id"]
        r = client.post("/api/free-order", json={"job_id": job_id},
                        headers={**auth, "X-Forwarded-For": "6.6.6.6, 203.0.113.9"})
    assert r.status_code == 429
    # someone else, somewhere else, still gets theirs
    auth = signed_in(store, "user-far", "tok-far")
    job_id = client.post("/api/digitize", headers=auth, **_form()).json()["job_id"]
    r = client.post("/api/free-order", json={"job_id": job_id},
                    headers={**auth, "X-Forwarded-For": "203.0.113.9, 198.51.100.7"})
    assert r.status_code == 200


def test_someone_elses_design_cannot_be_claimed_and_the_offer_can_be_switched_off(client, store, monkeypatch):
    job_id = upload(client).json()["job_id"]  # a guest's, from another browser
    auth = signed_in(store)
    assert client.post("/api/free-order", json={"job_id": job_id}, headers=auth).status_code == 404

    mine = client.post("/api/digitize", headers=auth, **_form()).json()["job_id"]
    table = {**catalog.pricing_table(), "first_design_free": False}
    monkeypatch.setattr("app.routers.free.pricing_table", lambda: table)
    assert client.get("/api/me/offer", headers=auth).json() == {"free_design": "off"}
    assert client.post("/api/free-order", json={"job_id": mine}, headers=auth).status_code == 409


def test_everything_free_switch_gives_every_design_free_and_keeps_the_first_free_one(client, store, monkeypatch):
    table = {**catalog.pricing_table(), "everything_free": True}
    monkeypatch.setattr("app.routers.free.pricing_table", lambda: table)
    auth = signed_in(store, email="new@shop.example", email_verified=False)
    assert client.get("/api/me/offer", headers=auth).json() == {"free_design": "available", "everything_free": True}

    # a guest still signs in to download
    guest_job = upload(client).json()["job_id"]
    assert client.post("/api/free-order", json={"job_id": guest_job}, headers=H()).status_code == 401

    # several designs, no email confirmation, no daily limit per network
    jobs = [client.post("/api/digitize", headers=auth, **_form()).json()["job_id"] for _ in range(5)]
    for job_id in jobs:
        r = client.post("/api/free-order", json={"job_id": job_id}, headers=auth)
        assert r.status_code == 200, r.text
        order = client.get(f"/api/orders/{r.json()['order_id']}", headers=auth).json()
        assert order["status"] == "paid" and order["free"] and order["free_testing"]
        assert order["amount_total_cents"] == 0
        assert client.get(f"/api/jobs/{job_id}/download", headers=auth).status_code == 200
    assert not store.free_claims  # nothing recorded against the customer's own free design

    # switched back off: the customer's first free design is still theirs
    table["everything_free"] = False
    auth = signed_in(store, email="new@shop.example", email_verified=True)
    assert client.get("/api/me/offer", headers=auth).json() == {"free_design": "available"}
