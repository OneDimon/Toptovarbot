import io
import os
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image
import psycopg
import pytest

from core.app import create_app
from core.db import DatabasePool
from core.devtools.sign_init_data import build_init_data
from core.errors import CoreError
from core.migrate import apply_migrations
from core.survey.operations import create_survey
from core.survey.schemas import CreateSurveyRequest


BOT_TOKEN = "test-mandatory-photos-bot-token"
SERVICE_TOKEN = "test-mandatory-photos-service-token"
SELLER_A = 990000930001
SELLER_B = 990000930002
BUYER_A = 990000930003
BUYER_B = 990000930004
ALL_USERS = (SELLER_A, SELLER_B, BUYER_A, BUYER_B)
INTERNAL_HEADERS = {"Authorization": f"Bearer {SERVICE_TOKEN}"}


def _test_dsn() -> str:
    return os.getenv(
        "CORE_TEST_DATABASE_URL",
        os.getenv("CORE_DATABASE_URL", "postgresql://postgres@127.0.0.1:5432/toptovar_test"),
    )


def _tiny_image_bytes(fmt: str = "JPEG") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), color=(30, 120, 210)).save(buf, format=fmt)
    return buf.getvalue()


def _cleanup_users() -> None:
    with psycopg.connect(_test_dsn()) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM core_survey_responses WHERE seller_id = ANY(%s) OR survey_id IN (SELECT id FROM core_surveys WHERE buyer_id = ANY(%s))",
                (list(ALL_USERS), list(ALL_USERS)),
            )
            cur.execute(
                "DELETE FROM core_survey_assignments WHERE seller_id = ANY(%s) OR survey_id IN (SELECT id FROM core_surveys WHERE buyer_id = ANY(%s))",
                (list(ALL_USERS), list(ALL_USERS)),
            )
            cur.execute("DELETE FROM core_surveys WHERE buyer_id = ANY(%s)", (list(ALL_USERS),))
            cur.execute("DELETE FROM core_outbox WHERE aggregate_type IN ('product', 'survey')")
            cur.execute("DELETE FROM core_idempotency WHERE operation = 'publish_product'")
            cur.execute("DELETE FROM product WHERE user_id = ANY(%s)", (list(ALL_USERS),))
            cur.execute("DELETE FROM location WHERE user_id = ANY(%s)", (list(ALL_USERS),))
            cur.execute("DELETE FROM contacts WHERE user_id = ANY(%s)", (list(ALL_USERS),))
            cur.execute("DELETE FROM core_media WHERE owner_user_id = ANY(%s)", (list(ALL_USERS),))
            cur.execute("DELETE FROM core_sessions WHERE user_id = ANY(%s)", (list(ALL_USERS),))
            cur.execute("DELETE FROM users WHERE user_id = ANY(%s)", (list(ALL_USERS),))
        conn.commit()


@pytest.fixture(scope="module", autouse=True)
def ensure_schema() -> None:
    apply_migrations(_test_dsn())


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch, tmp_path):
    monkeypatch.setenv("CORE_ENV", "test")
    monkeypatch.setenv("BOT_TOKEN", BOT_TOKEN)
    monkeypatch.setenv("CORE_SERVICE_TOKEN", SERVICE_TOKEN)
    monkeypatch.setenv("CORE_ALLOWED_ORIGINS", "https://testserver")
    monkeypatch.setenv("CORE_MEDIA_DIR", str(tmp_path / "media"))

    _cleanup_users()
    pool = DatabasePool(_test_dsn())
    app = create_app(db_pool=pool)
    with TestClient(app, base_url="https://testserver") as tc:
        try:
            yield tc, pool
        finally:
            _cleanup_users()


def _login(tc: TestClient, user_id: int) -> dict[str, str]:
    resp = tc.post(
        "/api/v1/auth/telegram-webapp",
        json={"init_data": build_init_data(user_id=user_id, bot_token=BOT_TOKEN)},
    )
    assert resp.status_code == 200
    return {"X-TT-CSRF": resp.cookies["tt_csrf"], "Origin": "https://testserver"}


def _seed_seller(user_id: int, *, with_photo: bool = False) -> None:
    with psycopg.connect(_test_dsn()) as conn:
        conn.execute(
            """
            INSERT INTO users (user_id, active_role, rights, subscription, offerta, tfone, city, organization)
            VALUES (%s, 'seller', 'user', TRUE, TRUE, '+79990001122', 'Москва', 'ИП Тест Фото')
            ON CONFLICT (user_id) DO UPDATE SET
                subscription = EXCLUDED.subscription,
                offerta = EXCLUDED.offerta,
                tfone = EXCLUDED.tfone,
                city = EXCLUDED.city,
                organization = EXCLUDED.organization
            """,
            (user_id,),
        )
        conn.execute("DELETE FROM location WHERE user_id = %s", (user_id,))
        conn.execute(
            """
            INSERT INTO location (user_id, name_of_place, sector, line, photo)
            VALUES (%s, 'р-к Садовод', 'А', '12', %s)
            """,
            (user_id, "img/seller_location.jpg" if with_photo else None),
        )
        conn.execute("DELETE FROM contacts WHERE user_id = %s", (user_id,))
        conn.execute(
            "INSERT INTO contacts (user_id, contacts_type, contacts) VALUES (%s, 'telegram', %s)",
            (user_id, f"@seller_{user_id}"),
        )
        conn.commit()


def _seed_buyer(user_id: int) -> None:
    with psycopg.connect(_test_dsn()) as conn:
        conn.execute(
            """
            INSERT INTO users (user_id, active_role, rights, offerta, tfone, city)
            VALUES (%s, 'buyer', 'user', TRUE, '+79990001122', 'Москва')
            ON CONFLICT (user_id) DO UPDATE SET
                offerta = EXCLUDED.offerta,
                tfone = EXCLUDED.tfone,
                city = EXCLUDED.city
            """,
            (user_id,),
        )
        conn.commit()


def _product_payload(**overrides) -> dict:
    base = {
        "name": "Куртка зимняя",
        "description": "Тёплая, размер M",
        "category": "Одежда",
        "category_two": "Верхняя",
        "category_three": "Куртки",
        "price": 3500,
        "photo": "https://example.com/a.jpg",
    }
    base.update(overrides)
    return base


def test_seller_location_photo_mandatory_and_access_control(client) -> None:
    tc, _ = client
    _seed_seller(SELLER_A, with_photo=False)
    _seed_seller(SELLER_B, with_photo=False)

    # NEU: unauthenticated read
    assert tc.get("/api/v1/seller/location/photo").status_code == 401

    headers_a = _login(tc, SELLER_A)

    # NEG: missing location photo blocks seller readiness and product publish
    roles_before = tc.get("/api/v1/me/roles")
    assert roles_before.status_code == 200
    seller_state = roles_before.json()["seller"]
    assert seller_state["ready"] is False
    assert "location_photo" in seller_state["missing"]

    assert tc.get("/api/v1/seller/location/photo").status_code == 404

    blocked_pub = tc.post(
        "/api/v1/products/publish",
        json=_product_payload(),
        headers={**headers_a, "Idempotency-Key": f"blocked-{uuid4().hex}"},
    )
    assert blocked_pub.status_code == 403
    assert "location_photo" in blocked_pub.json()["error"]["details"]["missing"]

    # POS: upload JPEG makes seller ready and serves private no-store JPEG
    up_resp = tc.post(
        "/api/v1/seller/location/photo",
        files={"file": ("point.jpg", _tiny_image_bytes("JPEG"), "image/jpeg")},
        headers=headers_a,
    )
    assert up_resp.status_code == 200

    roles_after = tc.get("/api/v1/me/roles")
    assert roles_after.status_code == 200
    assert roles_after.json()["seller"]["ready"] is True
    assert roles_after.json()["seller"]["missing"] == []

    photo_resp = tc.get("/api/v1/seller/location/photo")
    assert photo_resp.status_code == 200
    assert photo_resp.headers["content-type"].startswith("image/jpeg")
    assert photo_resp.headers.get("cache-control") == "private, no-store"
    assert photo_resp.content.startswith(b"\xff\xd8\xff")

    # IDEMP / NEU: re-uploading photo preserves readiness and updates media cleanly
    up_again = tc.post(
        "/api/v1/seller/location/photo",
        files={"file": ("point2.jpg", _tiny_image_bytes("JPEG"), "image/jpeg")},
        headers=headers_a,
    )
    assert up_again.status_code == 200
    assert tc.get("/api/v1/me/roles").json()["seller"]["ready"] is True
    assert tc.get("/api/v1/seller/location/photo").status_code == 200

    # SEC: another seller cannot fetch SELLER_A's location photo
    _login(tc, SELLER_B)
    other_photo = tc.get("/api/v1/seller/location/photo")
    assert other_photo.status_code in (403, 404)


def test_product_publish_photo_validation_and_security(client) -> None:
    tc, _ = client
    _seed_seller(SELLER_A, with_photo=True)
    _seed_seller(SELLER_B, with_photo=True)

    # SEC: upload a product photo as SELLER_B first
    headers_b = _login(tc, SELLER_B)
    up_b = tc.post(
        "/api/v1/products/photos",
        files={"file": ("b.jpg", _tiny_image_bytes("JPEG"), "image/jpeg")},
        headers=headers_b,
    )
    assert up_b.status_code == 201
    other_media_url = up_b.json()["photo_url"]

    headers_a = _login(tc, SELLER_A)

    # NEG & BND: missing, placeholders, bad paths, traversal, backslash, non-existent UUID, other user's UUID
    invalid_photos = [
        None,
        "",
        "   ",
        "none",
        "NONE",
        "null",
        "нет",
        "не указано",
        "bad/path.jpg",
        "img/../secret.jpg",
        "img\\test.jpg",
        "img/.jpg",
        "ftp://example.com/a.jpg",
        "https://a.co",
        "https://example.com/a b.jpg",
        f"/api/v1/products/photos/{uuid4()}",
        "/api/v1/products/photos/not-a-uuid",
        other_media_url,
    ]

    missing_payload = _product_payload()
    missing_payload.pop("photo")
    r_missing = tc.post(
        "/api/v1/products/publish",
        json=missing_payload,
        headers={**headers_a, "Idempotency-Key": f"neg-missing-{uuid4().hex}"},
    )
    assert r_missing.status_code == 422

    for bad_photo in invalid_photos:
        r_bad = tc.post(
            "/api/v1/products/publish",
            json=_product_payload(photo=bad_photo),
            headers={**headers_a, "Idempotency-Key": f"neg-{uuid4().hex}"},
        )
        assert r_bad.status_code == 422, f"Expected 422 for photo={bad_photo!r}, got {r_bad.status_code}"

    # NEU: failed validations must not create products
    with psycopg.connect(_test_dsn()) as conn:
        cnt = conn.execute("SELECT COUNT(*) FROM product WHERE user_id = %s", (SELLER_A,)).fetchone()[0]
        assert cnt == 0

    # POS: own uploaded product photo
    up_a = tc.post(
        "/api/v1/products/photos",
        files={"file": ("a.jpg", _tiny_image_bytes("JPEG"), "image/jpeg")},
        headers=headers_a,
    )
    assert up_a.status_code == 201
    own_photo_url = up_a.json()["photo_url"]

    idem_key = f"pos-own-{uuid4().hex}"
    pub_own = tc.post(
        "/api/v1/products/publish",
        json=_product_payload(photo=own_photo_url),
        headers={**headers_a, "Idempotency-Key": idem_key},
    )
    assert pub_own.status_code == 200
    assert pub_own.json()["product"]["photo"] == own_photo_url

    # IDEMP: replay with same key and payload
    replay = tc.post(
        "/api/v1/products/publish",
        json=_product_payload(photo=own_photo_url),
        headers={**headers_a, "Idempotency-Key": idem_key},
    )
    assert replay.status_code == 200
    assert replay.json()["idempotent_replay"] is True
    assert replay.json()["product"]["id"] == pub_own.json()["product"]["id"]

    # POS: valid img/test.jpg and valid https://example.com/a.jpg
    for valid_photo in ("img/test.jpg", "https://example.com/a.jpg"):
        r_ok = tc.post(
            "/api/v1/products/publish",
            json=_product_payload(photo=valid_photo),
            headers={**headers_a, "Idempotency-Key": f"pos-{uuid4().hex}"},
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["product"]["photo"] == valid_photo

    # POS & NEG on internal publish
    r_int_ok = tc.post(
        "/internal/v1/products/publish",
        json=_product_payload(photo="img/test.jpg"),
        headers={
            **INTERNAL_HEADERS,
            "X-TT-Acting-User": str(SELLER_A),
            "Idempotency-Key": f"int-pos-{uuid4().hex}",
        },
    )
    assert r_int_ok.status_code == 200

    r_int_bad = tc.post(
        "/internal/v1/products/publish",
        json=_product_payload(photo="img/../secret.jpg"),
        headers={
            **INTERNAL_HEADERS,
            "X-TT-Acting-User": str(SELLER_A),
            "Idempotency-Key": f"int-neg-{uuid4().hex}",
        },
    )
    assert r_int_bad.status_code == 422


def test_survey_create_photo_validation_and_security(client) -> None:
    tc, pool = client
    _seed_buyer(BUYER_A)
    _seed_buyer(BUYER_B)

    # SEC: upload a survey photo as BUYER_B
    headers_b = _login(tc, BUYER_B)
    up_b = tc.post(
        "/api/v1/surveys/photos",
        files={"file": ("b.jpg", _tiny_image_bytes("JPEG"), "image/jpeg")},
        headers=headers_b,
    )
    assert up_b.status_code == 201
    other_survey_photo = up_b.json()["photo_url"]

    headers_a = _login(tc, BUYER_A)

    # NEG & BND on public API
    r_missing = tc.post(
        "/api/v1/surveys",
        json={"product_name": "Кроссовки", "status": "active"},
        headers=headers_a,
    )
    assert r_missing.status_code == 422

    public_invalid = [
        None,
        "",
        "   ",
        "none",
        "NONE",
        "null",
        "нет",
        "не указано",
        "https://example.com/a.jpg",
        "img/a.jpg",
        "img\\a.jpg",
        f"/api/v1/surveys/photos/{uuid4()}",
        "/api/v1/surveys/photos/not-a-uuid",
        other_survey_photo,
    ]
    for bad_photo in public_invalid:
        r_bad = tc.post(
            "/api/v1/surveys",
            json={"product_name": "Кроссовки", "photo_url": bad_photo, "status": "active"},
            headers=headers_a,
        )
        assert r_bad.status_code == 422, f"Expected 422 on public survey for {bad_photo!r}, got {r_bad.status_code}"

    # NEU: no survey created from failed public requests
    with psycopg.connect(_test_dsn()) as conn:
        cnt = conn.execute("SELECT COUNT(*) FROM core_surveys WHERE buyer_id = %s", (BUYER_A,)).fetchone()[0]
        assert cnt == 0

    # POS: upload own survey photo and create survey on public API
    up_a = tc.post(
        "/api/v1/surveys/photos",
        files={"file": ("a.jpg", _tiny_image_bytes("JPEG"), "image/jpeg")},
        headers=headers_a,
    )
    assert up_a.status_code == 201
    own_survey_photo = up_a.json()["photo_url"]

    created = tc.post(
        "/api/v1/surveys",
        json={"product_name": "Кроссовки", "photo_url": own_survey_photo, "status": "active"},
        headers=headers_a,
    )
    assert created.status_code in (200, 201)
    assert created.json()["photo_url"] == own_survey_photo

    # IDEMP: active duplicate survey returns existing survey
    dup = tc.post(
        "/api/v1/surveys",
        json={"product_name": "Кроссовки", "photo_url": own_survey_photo, "status": "active"},
        headers=headers_a,
    )
    assert dup.status_code == 200
    assert dup.json()["id"] == created.json()["id"]

    # POS on internal API: img/*.{jpg,jpeg,png,webp}, https://..., and core_media survey UUID
    for idx, valid_photo in enumerate(
        ("img/a.jpg", "https://example.com/p.jpg", own_survey_photo),
        start=1,
    ):
        r_int_ok = tc.post(
            "/internal/v1/surveys",
            headers=INTERNAL_HEADERS,
            json={
                "buyer_id": BUYER_A,
                "product_name": f"Товар {idx}",
                "photo_url": valid_photo,
                "status": "draft",
            },
        )
        assert r_int_ok.status_code == 200
        assert r_int_ok.json()["photo_url"] == valid_photo

    # NEG & BND on internal API
    r_int_missing = tc.post(
        "/internal/v1/surveys",
        headers=INTERNAL_HEADERS,
        json={"buyer_id": BUYER_A, "product_name": "Без фото", "status": "draft"},
    )
    assert r_int_missing.status_code == 422

    internal_invalid = [
        "",
        "   ",
        "none",
        "NONE",
        "null",
        "нет",
        "не указано",
        "img/../secret.jpg",
        "img\\a.jpg",
        "img/a.svg",
        "img/.jpg",
        "https://a.co",
        "https://example.com/p space.jpg",
        f"/api/v1/surveys/photos/{uuid4()}",
    ]
    for bad_photo in internal_invalid:
        r_int_bad = tc.post(
            "/internal/v1/surveys",
            headers=INTERNAL_HEADERS,
            json={
                "buyer_id": BUYER_A,
                "product_name": "Плохое фото",
                "photo_url": bad_photo,
                "status": "draft",
            },
        )
        assert r_int_bad.status_code == 422, f"Expected 422 on internal survey for {bad_photo!r}"

    # NEG: operations.create_survey defense-in-depth guard
    with pool.connection() as conn:
        for bad_op_photo in ("", "   ", "NONE", "нет", "не указано"):
            with pytest.raises(CoreError) as exc_info:
                create_survey(
                    conn,
                    buyer_id=BUYER_A,
                    payload=CreateSurveyRequest.model_construct(
                        buyer_id=BUYER_A,
                        category_id=None,
                        category_name=None,
                        product_name="Guard check",
                        photo_url=bad_op_photo,
                        status="draft",
                        seller_ids=[],
                    ),
                )
            assert exc_info.value.status_code == 422
            assert exc_info.value.code == "invalid_photo"
