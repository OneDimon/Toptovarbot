from concurrent.futures import ThreadPoolExecutor
import io
import os
from pathlib import Path
from threading import Barrier

from fastapi.testclient import TestClient
from PIL import Image
import pytest

from core.app import create_app
from core.db import DatabasePool
from core.devtools.sign_init_data import build_init_data
from core.seller.api import internal_router as seller_internal_router
from core.seller.api import public_router as seller_public_router

TEST_DB_URL = os.getenv(
    "CORE_TEST_DATABASE_URL",
    "postgresql://postgres@127.0.0.1:5432/toptovar_test",
)
BOT_TOKEN = "test-bot-token-12345"
SERVICE_TOKEN = "test-service-token-12345"
MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "migrations"


def _make_image_bytes(fmt: str, size: tuple[int, int] = (16, 16)) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", size, color=(120, 40, 200))
    img.save(buf, format=fmt)
    return buf.getvalue()


@pytest.fixture()
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("BOT_TOKEN", BOT_TOKEN)
    monkeypatch.setenv("CORE_SERVICE_TOKEN", SERVICE_TOKEN)
    monkeypatch.setenv("CORE_DATABASE_URL", TEST_DB_URL)
    monkeypatch.setenv("CORE_ALLOWED_ORIGINS", "https://testserver")
    monkeypatch.setenv("CORE_MEDIA_DIR", str(tmp_path / "media"))

    pool = DatabasePool(TEST_DB_URL)
    pool.open()
    with pool.connection() as conn:
        with conn.cursor() as cur:
            for name in ("0200_seller.sql", "0201_seller_contact_idempotency.sql"):
                cur.execute((MIGRATIONS_DIR / name).read_text(encoding="utf-8"))
            cur.execute("DELETE FROM core_sessions")
            cur.execute("DELETE FROM location WHERE user_id IN (991001, 991002)")
            cur.execute("DELETE FROM contacts WHERE user_id IN (991001, 991002)")
            cur.execute("DELETE FROM core_media WHERE owner_user_id IN (991001, 991002)")
            cur.execute("DELETE FROM referral WHERE user_id IN (991001, 991002)")
            cur.execute("DELETE FROM users WHERE user_id IN (991001, 991002)")

    app = create_app(db_pool=pool)
    existing_paths = {getattr(r, "path", None) for r in app.routes}
    if "/api/v1/seller/profile" not in existing_paths:
        app.include_router(seller_public_router)
        app.include_router(seller_internal_router)

    with TestClient(app, base_url="https://testserver") as tc:
        yield tc, pool

    pool.close()


def _login_webapp(tc: TestClient, user_id: int) -> str:
    init_data = build_init_data(user_id=user_id, bot_token=BOT_TOKEN)
    resp = tc.post("/api/v1/auth/telegram-webapp", json={"init_data": init_data})
    assert resp.status_code == 200
    csrf = resp.cookies.get("tt_csrf")
    assert csrf
    return csrf


def test_seller_organization_and_location(client):
    tc, _ = client
    csrf = _login_webapp(tc, 991001)
    headers = {"X-TT-CSRF": csrf, "Origin": "https://testserver"}

    r_prof = tc.get("/api/v1/seller/profile")
    assert r_prof.status_code == 200
    assert r_prof.json()["user_id"] == 991001
    assert r_prof.json()["location"] is None

    r_org = tc.put(
        "/api/v1/seller/organization",
        json={"organization": "ООО ТопТовар"},
        headers=headers,
    )
    assert r_org.status_code == 200
    assert r_org.json()["organization"] == "ООО ТопТовар"

    r_loc = tc.put(
        "/api/v1/seller/location",
        json={
            "name_of_place": "Садовод",
            "sector": "А",
            "building": "1",
            "floar": "2",
            "line": "14",
            "place": "22",
            "address": "МКАД 14 км",
        },
        headers=headers,
    )
    assert r_loc.status_code == 200
    loc = r_loc.json()
    assert loc["name_of_place"] == "Садовод"
    assert loc["line"] == "14"
    assert loc["place"] == "22"


def test_seller_location_photo_validation_and_reencode(client):
    tc, _ = client
    csrf = _login_webapp(tc, 991001)
    headers = {"X-TT-CSRF": csrf, "Origin": "https://testserver"}

    # Valid JPEG, PNG, WEBP
    for fmt, mime, ext in [
        ("JPEG", "image/jpeg", "jpg"),
        ("PNG", "image/png", "png"),
        ("WEBP", "image/webp", "webp"),
    ]:
        img_bytes = _make_image_bytes(fmt)
        r_up = tc.post(
            "/api/v1/seller/location/photo",
            files={"file": (f"shop.{ext}", img_bytes, mime)},
            headers=headers,
        )
        assert r_up.status_code == 200
        body = r_up.json()
        assert body["content_type"] == mime
        assert body["size_bytes"] > 0

    # Reject SVG
    r_svg = tc.post(
        "/api/v1/seller/location/photo",
        files={"file": ("bad.svg", b"<svg xmlns='http://www.w3.org/2000/svg'></svg>", "image/svg+xml")},
        headers=headers,
    )
    assert r_svg.status_code == 400
    assert r_svg.json()["error"]["code"] == "unsupported_media_type"

    # Reject HTML
    r_html = tc.post(
        "/api/v1/seller/location/photo",
        files={"file": ("bad.html", b"<!DOCTYPE html><html><body>x</body></html>", "text/html")},
        headers=headers,
    )
    assert r_html.status_code == 400
    assert r_html.json()["error"]["code"] == "unsupported_media_type"

    # Reject > 10 MB
    oversized = b"\xff\xd8\xff" + (b"\x00" * (10 * 1024 * 1024 + 10))
    r_big = tc.post(
        "/api/v1/seller/location/photo",
        files={"file": ("big.jpg", oversized, "image/jpeg")},
        headers=headers,
    )
    assert r_big.status_code == 413
    assert r_big.json()["error"]["code"] == "file_too_large"


def test_seller_contacts_crud_and_validation(client):
    tc, _ = client
    csrf = _login_webapp(tc, 991001)
    headers = {"X-TT-CSRF": csrf, "Origin": "https://testserver"}

    # Invalid formats
    r_bad_tg = tc.post(
        "/api/v1/seller/contacts",
        json={"contacts_type": "telegram", "contacts": "not_a_tg"},
        headers=headers,
    )
    assert r_bad_tg.status_code == 422
    assert r_bad_tg.json()["error"]["code"] == "invalid_contact_format"

    r_bad_vk = tc.post(
        "/api/v1/seller/contacts",
        json={"contacts_type": "admin_vk_link", "contacts": "https://example.com/123"},
        headers=headers,
    )
    assert r_bad_vk.status_code == 422

    # Valid add
    r_tg = tc.post(
        "/api/v1/seller/contacts",
        json={"contacts_type": "telegram", "contacts": "@seller_shop"},
        headers=headers,
    )
    assert r_tg.status_code == 201
    tg_id = r_tg.json()["id"]

    r_wa = tc.post(
        "/api/v1/seller/contacts",
        json={"contacts_type": "whatsapp_link", "contacts": "+79991234567"},
        headers=headers,
    )
    assert r_wa.status_code == 201

    r_vk = tc.post(
        "/api/v1/seller/contacts",
        json={"contacts_type": "admin_vk_link", "contacts": "https://vk.com/seller_shop"},
        headers=headers,
    )
    assert r_vk.status_code == 201

    # Edit
    r_edit = tc.patch(
        f"/api/v1/seller/contacts/{tg_id}",
        json={"contacts": "https://t.me/seller_shop_new"},
        headers=headers,
    )
    assert r_edit.status_code == 200
    assert r_edit.json()["contacts"] == "https://t.me/seller_shop_new"

    # Delete
    r_del = tc.delete(f"/api/v1/seller/contacts/{tg_id}", headers=headers)
    assert r_del.status_code == 204


def test_seller_contacts_replay_concurrently(client):
    tc, _ = client
    headers = {
        "X-TT-CSRF": _login_webapp(tc, 991001),
        "Origin": "https://testserver",
        "Idempotency-Key": "create-seller-contact",
    }
    payload = {"contacts_type": "telegram", "contacts": "@seller_shop"}
    start = Barrier(2, timeout=5)

    def create():
        start.wait()
        return tc.post("/api/v1/seller/contacts", json=payload, headers=headers)

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(create)
        second = executor.submit(create)
        responses = [first.result(), second.result()]

    assert [response.status_code for response in responses] == [201, 201]
    contact = responses[0].json()
    assert responses[1].json() == contact

    conflict = tc.post(
        "/api/v1/seller/contacts",
        json={**payload, "contacts": "@different_shop"},
        headers=headers,
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "idempotency_conflict"
    assert tc.get("/api/v1/seller/contacts").json() == [contact]

    headers["X-TT-CSRF"] = _login_webapp(tc, 991002)
    other_seller = tc.post("/api/v1/seller/contacts", json=payload, headers=headers)
    assert other_seller.status_code == 201
    assert other_seller.json()["user_id"] == 991002
    assert other_seller.json()["id"] != contact["id"]


def test_seller_foreign_edit_forbidden(client):
    tc, _ = client
    csrf1 = _login_webapp(tc, 991001)
    h1 = {"X-TT-CSRF": csrf1, "Origin": "https://testserver"}
    r_tg = tc.post(
        "/api/v1/seller/contacts",
        json={"contacts_type": "telegram", "contacts": "@owner_seller"},
        headers=h1,
    )
    assert r_tg.status_code == 201
    contact_id = r_tg.json()["id"]

    # Login as another user
    csrf2 = _login_webapp(tc, 991002)
    h2 = {"X-TT-CSRF": csrf2, "Origin": "https://testserver"}

    r_patch = tc.patch(
        f"/api/v1/seller/contacts/{contact_id}",
        json={"contacts": "@hacker"},
        headers=h2,
    )
    assert r_patch.status_code == 403
    assert r_patch.json()["error"]["code"] == "forbidden"

    r_del = tc.delete(f"/api/v1/seller/contacts/{contact_id}", headers=h2)
    assert r_del.status_code == 403
    assert r_del.json()["error"]["code"] == "forbidden"

    r_org = tc.put(
        "/api/v1/seller/profile/991001/organization",
        json={"organization": "Hacked"},
        headers=h2,
    )
    assert r_org.status_code == 403
    assert r_org.json()["error"]["code"] == "forbidden"
