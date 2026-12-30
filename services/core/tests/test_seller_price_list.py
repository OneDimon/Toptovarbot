"""Seller price list, duplicate prevention, and availability changes (TOV-040)."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from core.tests.test_publication import client, _login_webapp, _product_payload, SELLER_WITH_SUB, SELLER_NO_SUB


def test_price_list_duplicate_and_availability(client):
    tc, pool = client
    run_id = uuid4().hex
    csrf = _login_webapp(tc, SELLER_WITH_SUB)
    headers = {"X-TT-CSRF": csrf, "Idempotency-Key": f"price-list-create-{run_id}"}
    created = tc.post("/api/v1/products/publish", json=_product_payload(name="Прайс товар"), headers=headers)
    assert created.status_code == 200, created.text
    product_id = created.json()["product"]["id"]

    listed = tc.get("/api/v1/products", params={"q": "Прайс"})
    assert listed.status_code == 200
    assert [p["id"] for p in listed.json()["items"]] == [product_id]
    assert tc.get("/api/v1/products", params={"q": "отсутствует"}).json() == {"items": []}

    duplicate = tc.post("/api/v1/products/publish", json=_product_payload(name="Прайс товар"),
                        headers={**headers, "Idempotency-Key": f"price-list-duplicate-{run_id}"})
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "product_duplicate"
    assert duplicate.json()["error"]["details"] == {"product_id": product_id, "name": "Прайс товар"}

    endpoint = f"/api/v1/products/{product_id}/availability"
    assert tc.patch(endpoint, json={"available": False}, headers={"X-TT-CSRF": csrf}).status_code == 400
    update_headers = {**headers, "Idempotency-Key": f"price-list-update-{run_id}"}
    changed = tc.patch(endpoint, json={"available": False, "price": 0, "quantity": 0}, headers=update_headers)
    assert changed.status_code == 200, changed.text
    assert changed.json()["available"] is False
    assert changed.json()["price"] == 0
    assert changed.json()["quantity"] == 0
    replay = tc.patch(endpoint, json={"available": False, "price": 0, "quantity": 0}, headers=update_headers)
    assert replay.status_code == 200 and replay.json() == changed.json()

    repub_headers = {**headers, "Idempotency-Key": f"price-list-republish-{run_id}"}
    def republish():
        return tc.patch(endpoint, json={"available": True, "republish": True}, headers=repub_headers)

    with ThreadPoolExecutor(max_workers=2) as threads:
        first, second = threads.submit(republish), threads.submit(republish)
        repub, concurrent_replay = first.result(), second.result()
    assert repub.status_code == 200, repub.text
    assert concurrent_replay.status_code == 200, concurrent_replay.text
    event_id = repub.json()["outbox_event_id"]
    assert event_id != created.json()["outbox_event_id"]
    assert concurrent_replay.json()["outbox_event_id"] == event_id
    with pool.connection() as conn:
        count = conn.execute(
            "SELECT count(*) AS n FROM core_outbox WHERE aggregate_type = 'product' AND aggregate_id = %s",
            (str(product_id),),
        ).fetchone()["n"]
    assert count == 2


def test_availability_rejects_other_seller_and_invalid_values(client):
    tc, _ = client
    run_id = uuid4().hex
    csrf = _login_webapp(tc, SELLER_WITH_SUB)
    created = tc.post("/api/v1/products/publish", json=_product_payload(name="Чужой прайс"),
                      headers={"X-TT-CSRF": csrf, "Idempotency-Key": f"other-price-create-{run_id}"})
    assert created.status_code == 200
    product_id = created.json()["product"]["id"]
    assert tc.patch(f"/api/v1/products/{product_id}/availability", json={"available": False, "price": -1},
                    headers={"X-TT-CSRF": csrf, "Idempotency-Key": f"invalid-price-{run_id}"}).status_code == 422
    other_csrf = _login_webapp(tc, SELLER_NO_SUB)
    denied = tc.patch(f"/api/v1/products/{product_id}/availability", json={"available": False},
                      headers={"X-TT-CSRF": other_csrf, "Idempotency-Key": f"other-owner-{run_id}"})
    assert denied.status_code == 403
