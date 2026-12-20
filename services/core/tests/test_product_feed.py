import io
import os
from pathlib import Path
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
from core.publication.operations import get_public_product_photo_file


BOT_TOKEN = "test-product-feed-bot-token"
SERVICE_TOKEN = "test-product-feed-service-token"
SELLER_A = 990000940001
SELLER_B = 990000940002
SELLER_HIDDEN = 990000940003
BUYER_NO_SUB = 990000940004
ALL_USERS = (SELLER_A, SELLER_B, SELLER_HIDDEN, BUYER_NO_SUB)


def _test_dsn() -> str:
    return os.getenv(
        "CORE_TEST_DATABASE_URL",
        os.getenv("CORE_DATABASE_URL", "postgresql://postgres@127.0.0.1:5432/toptovar_test"),
    )


def _tiny_image_bytes(fmt: str = "JPEG") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), color=(40, 140, 220)).save(buf, format=fmt)
    return buf.getvalue()


def _cleanup_users() -> None:
    with psycopg.connect(_test_dsn()) as conn:
        with conn.cursor() as cur:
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
def client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    media_dir = tmp_path / "media"
    bot_img_root = tmp_path / "bot_root"
    media_dir.mkdir(parents=True, exist_ok=True)
    (bot_img_root / "img").mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("CORE_ENV", "test")
    monkeypatch.setenv("BOT_TOKEN", BOT_TOKEN)
    monkeypatch.setenv("CORE_SERVICE_TOKEN", SERVICE_TOKEN)
    monkeypatch.setenv("CORE_ALLOWED_ORIGINS", "https://testserver")
    monkeypatch.setenv("CORE_MEDIA_DIR", str(media_dir))
    monkeypatch.setenv("BOT_IMG_ROOT", str(bot_img_root))

    _cleanup_users()
    pool = DatabasePool(_test_dsn())
    app = create_app(db_pool=pool)
    with TestClient(app, base_url="https://testserver") as tc:
        try:
            yield tc, pool, bot_img_root, media_dir
        finally:
            _cleanup_users()


def _login(tc: TestClient, user_id: int) -> dict[str, str]:
    resp = tc.post(
        "/api/v1/auth/telegram-webapp",
        json={"init_data": build_init_data(user_id=user_id, bot_token=BOT_TOKEN)},
    )
    assert resp.status_code == 200
    return {"X-TT-CSRF": resp.cookies["tt_csrf"], "Origin": "https://testserver"}


def _seed_seller(
    user_id: int,
    *,
    organization: str,
    market: str,
    sector: str = "А",
    building: str = "2",
    floar: str = "1",
    line: str = "12",
    place: str = "45",
    address: str = "МКАД 14 км",
) -> None:
    with psycopg.connect(_test_dsn()) as conn:
        conn.execute(
            """
            INSERT INTO users (user_id, active_role, rights, subscription, offerta, tfone, city, organization)
            VALUES (%s, 'seller', 'user', TRUE, TRUE, '+79990001122', 'Москва', %s)
            ON CONFLICT (user_id) DO UPDATE SET
                subscription = EXCLUDED.subscription,
                offerta = EXCLUDED.offerta,
                tfone = EXCLUDED.tfone,
                city = EXCLUDED.city,
                organization = EXCLUDED.organization
            """,
            (user_id, organization),
        )
        conn.execute(
            """
            INSERT INTO location (user_id, name_of_place, sector, building, floar, line, place, address, photo)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'img/seller_location.jpg')
            """,
            (user_id, market, sector, building, floar, line, place, address),
        )
        conn.execute("DELETE FROM contacts WHERE user_id = %s", (user_id,))
        conn.execute(
            "INSERT INTO contacts (user_id, contacts_type, contacts) VALUES (%s, 'telegram', %s)",
            (user_id, f"@seller_{user_id}"),
        )
        conn.commit()


def _seed_buyer_no_sub(user_id: int) -> None:
    with psycopg.connect(_test_dsn()) as conn:
        conn.execute(
            """
            INSERT INTO users (user_id, active_role, rights, subscription, offerta, tfone, city)
            VALUES (%s, 'buyer', 'user', FALSE, TRUE, '+79990009988', 'Москва')
            ON CONFLICT (user_id) DO UPDATE SET
                active_role = EXCLUDED.active_role,
                subscription = EXCLUDED.subscription
            """,
            (user_id,),
        )
        conn.commit()


def _insert_product(
    user_id: int,
    *,
    name: str,
    description: str = "Описание товара",
    category: str = "Одежда",
    category_two: str = "Верхняя",
    category_three: str = "Куртки",
    price: int = 1500,
    photo: str = "img/sample.jpg",
    available: bool = True,
) -> int:
    with psycopg.connect(_test_dsn()) as conn:
        row = conn.execute(
            """
            INSERT INTO product (
                user_id, name, description, category, category_two, category_three,
                price, photo, date_publication, available, publication_status
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, CURRENT_DATE, %s, 'published')
            RETURNING id
            """,
            (
                user_id,
                name,
                description,
                category,
                category_two,
                category_three,
                price,
                photo,
                available,
            ),
        ).fetchone()
        conn.commit()
        assert row is not None
        return int(row[0])


def test_tc_3_1_guest_and_unsubscribed_user_access(client) -> None:
    tc, _, _, _ = client
    _seed_seller(SELLER_A, organization="ООО Стиль", market="р-к Садовод")
    _seed_buyer_no_sub(BUYER_NO_SUB)

    headers_a = _login(tc, SELLER_A)
    up = tc.post(
        "/api/v1/products/photos",
        files={"file": ("item.jpg", _tiny_image_bytes("JPEG"), "image/jpeg")},
        headers=headers_a,
    )
    assert up.status_code == 201
    media_photo_url = up.json()["photo_url"]

    product_id = _insert_product(
        SELLER_A,
        name="Куртка Садовод",
        photo=media_photo_url,
        available=True,
    )

    # Clear cookies -> guest request without authentication
    tc.cookies.clear()
    guest_feed = tc.get("/api/v1/products/feed")
    assert guest_feed.status_code == 200
    body = guest_feed.json()
    matched = [item for item in body["items"] if item["id"] == product_id]
    assert len(matched) == 1
    item = matched[0]
    assert item["photo_url"] == f"/api/v1/products/{product_id}/photo"
    assert item["seller_organization"] == "ООО Стиль"
    assert item["seller_market"] == "р-к Садовод"
    assert item["seller_location_summary"] == "А, 2, 1, 12, 45, МКАД 14 км"

    guest_photo = tc.get(f"/api/v1/products/{product_id}/photo")
    assert guest_photo.status_code == 200
    assert guest_photo.headers["content-type"].startswith("image/jpeg")
    assert guest_photo.headers.get("cache-control") == "public, max-age=300"
    assert guest_photo.content.startswith(b"\xff\xd8\xff")

    # Authenticated user without subscription
    _login(tc, BUYER_NO_SUB)
    buyer_feed = tc.get("/api/v1/products/feed")
    assert buyer_feed.status_code == 200
    assert any(p["id"] == product_id for p in buyer_feed.json()["items"])
    buyer_photo = tc.get(f"/api/v1/products/{product_id}/photo")
    assert buyer_photo.status_code == 200


def test_tc_3_2_pagination_facets_and_filters(client) -> None:
    tc, _, _, _ = client
    # Seed older location first, then newer location for SELLER_A -> LATERAL picks latest
    _seed_seller(
        SELLER_A,
        organization="ИП Альфа",
        market="Старый Рынок",
        sector="Z",
        building="",
        floar="",
        line="",
        place="",
        address="",
    )
    _seed_seller(
        SELLER_A,
        organization="ИП Альфа",
        market="р-к Садовод",
        sector="А",
        building="1",
        floar="",
        line="5",
        place="10",
        address="",
    )
    _seed_seller(
        SELLER_B,
        organization="ООО БетаТрейд",
        market="ТЯК Москва",
        sector="Б",
        building="",
        floar="2",
        line="8",
        place="",
        address="Тихорецкий б-р, 1",
    )
    _seed_seller(
        SELLER_HIDDEN,
        organization="Скрытый Продавец",
        market="СкрытыйРынок",
    )

    seeded_available_ids: list[int] = []
    for idx in range(26):
        is_seller_a = idx % 2 == 0
        seller = SELLER_A if is_seller_a else SELLER_B
        category = "Обувь" if idx % 3 == 0 else "Одежда"
        cat_two = "Кроссовки" if idx == 5 else ("Зимняя" if idx % 2 == 0 else "Летняя")
        cat_three = "Беговые" if idx == 7 else "Повседневная"
        photo = "https://example.com/ext.jpg" if idx == 0 else f"img/item_{idx}.jpg"
        pid = _insert_product(
            seller,
            name=f"FeedBatchTOV031 Товар {idx:02d}",
            description=f"Подробное описание лота #{idx:02d} FeedBatchTOV031",
            category=category,
            category_two=cat_two,
            category_three=cat_three,
            price=1000 + idx * 50,
            photo=photo,
            available=True,
        )
        seeded_available_ids.append(pid)

    hidden_ids = [
        _insert_product(
            SELLER_A,
            name="FeedBatchTOV031 Скрытый 1",
            category="Обувь",
            available=False,
        ),
        _insert_product(
            SELLER_HIDDEN,
            name="FeedBatchTOV031 Скрытый 2",
            category="СкрытаяКатегория",
            available=False,
        ),
        _insert_product(
            SELLER_B,
            name="Недоступный товар 3",
            category="Электроника",
            available=False,
        ),
    ]

    tc.cookies.clear()

    # POS: 3-page cursor pagination across the 26 seeded items
    page1 = tc.get("/api/v1/products/feed", params={"limit": 10, "q": "FeedBatchTOV031"})
    assert page1.status_code == 200
    d1 = page1.json()
    assert len(d1["items"]) == 10
    assert d1["has_more"] is True
    assert d1["next_cursor"] == d1["items"][-1]["id"]

    page2 = tc.get(
        "/api/v1/products/feed",
        params={"limit": 10, "q": "FeedBatchTOV031", "cursor": d1["next_cursor"]},
    )
    assert page2.status_code == 200
    d2 = page2.json()
    assert len(d2["items"]) == 10
    assert d2["has_more"] is True
    assert d2["next_cursor"] == d2["items"][-1]["id"]

    page3 = tc.get(
        "/api/v1/products/feed",
        params={"limit": 10, "q": "FeedBatchTOV031", "cursor": d2["next_cursor"]},
    )
    assert page3.status_code == 200
    d3 = page3.json()
    assert len(d3["items"]) == 6
    assert d3["has_more"] is False
    assert d3["next_cursor"] is None

    collected_ids = [
        item["id"] for page in (d1["items"], d2["items"], d3["items"]) for item in page
    ]
    assert len(collected_ids) == 26
    assert len(set(collected_ids)) == 26
    assert collected_ids == sorted(seeded_available_ids, reverse=True)
    for hid in hidden_ids:
        assert hid not in collected_ids

    # Check photo_url formatting and location summaries on seeded items
    all_pages_items = d1["items"] + d2["items"] + d3["items"]
    by_id = {item["id"]: item for item in all_pages_items}
    assert by_id[seeded_available_ids[0]]["photo_url"] == "https://example.com/ext.jpg"
    assert by_id[seeded_available_ids[1]]["photo_url"] == f"/api/v1/products/{seeded_available_ids[1]}/photo"
    assert by_id[seeded_available_ids[0]]["seller_market"] == "р-к Садовод"
    assert by_id[seeded_available_ids[0]]["seller_location_summary"] == "А, 1, 5, 10"
    assert by_id[seeded_available_ids[1]]["seller_market"] == "ТЯК Москва"
    assert by_id[seeded_available_ids[1]]["seller_location_summary"] == "Б, 2, 8, Тихорецкий б-р, 1"

    # Facets: active categories/markets present, hidden/stale ones absent
    assert "Обувь" in d1["categories"]
    assert "Одежда" in d1["categories"]
    assert "СкрытаяКатегория" not in d1["categories"]
    assert "р-к Садовод" in d1["markets"]
    assert "ТЯК Москва" in d1["markets"]
    assert "СкрытыйРынок" not in d1["markets"]
    assert "Старый Рынок" not in d1["markets"]

    # POS: filters (category across 3 levels, market partial ILIKE, q across org/description, combined)
    cat_resp = tc.get("/api/v1/products/feed", params={"limit": 50, "category": "  обувь  "})
    assert cat_resp.status_code == 200
    cat_ids = {item["id"] for item in cat_resp.json()["items"]}
    expected_shoe_ids = {seeded_available_ids[i] for i in range(26) if i % 3 == 0}
    assert expected_shoe_ids.issubset(cat_ids)
    assert hidden_ids[0] not in cat_ids

    cat2_resp = tc.get("/api/v1/products/feed", params={"category": "кроссовки"})
    assert cat2_resp.status_code == 200
    assert any(item["id"] == seeded_available_ids[5] for item in cat2_resp.json()["items"])

    cat3_resp = tc.get("/api/v1/products/feed", params={"category": "БЕГОВЫЕ"})
    assert cat3_resp.status_code == 200
    assert any(item["id"] == seeded_available_ids[7] for item in cat3_resp.json()["items"])

    market_resp = tc.get("/api/v1/products/feed", params={"limit": 50, "market": "садовод"})
    assert market_resp.status_code == 200
    market_ids = {item["id"] for item in market_resp.json()["items"]}
    expected_sadovod_ids = {seeded_available_ids[i] for i in range(26) if i % 2 == 0}
    assert expected_sadovod_ids.issubset(market_ids)
    assert seeded_available_ids[1] not in market_ids

    org_q_resp = tc.get("/api/v1/products/feed", params={"limit": 50, "q": "БетаТрейд"})
    assert org_q_resp.status_code == 200
    org_ids = {item["id"] for item in org_q_resp.json()["items"]}
    expected_beta_ids = {seeded_available_ids[i] for i in range(26) if i % 2 == 1}
    assert expected_beta_ids.issubset(org_ids)
    assert seeded_available_ids[0] not in org_ids

    combined_resp = tc.get(
        "/api/v1/products/feed",
        params={"limit": 50, "category": "Обувь", "market": "ТЯК", "q": "лота #03"},
    )
    assert combined_resp.status_code == 200
    assert [item["id"] for item in combined_resp.json()["items"]] == [seeded_available_ids[3]]

    # NEU: non-matching search
    empty_resp = tc.get("/api/v1/products/feed", params={"q": "nonexistent_tov031_xyz_999"})
    assert empty_resp.status_code == 200
    assert empty_resp.json()["items"] == []
    assert empty_resp.json()["has_more"] is False
    assert empty_resp.json()["next_cursor"] is None

    # BND: limit and cursor bounds
    assert tc.get("/api/v1/products/feed", params={"limit": 1}).status_code == 200
    assert tc.get("/api/v1/products/feed", params={"limit": 50}).status_code == 200
    assert tc.get("/api/v1/products/feed", params={"limit": 0}).status_code == 422
    assert tc.get("/api/v1/products/feed", params={"limit": 51}).status_code == 422
    assert tc.get("/api/v1/products/feed", params={"cursor": 0}).status_code == 422
    assert tc.get("/api/v1/products/feed", params={"cursor": -1}).status_code == 422


def test_tc_3_3_photo_proxy_sources_and_security(client) -> None:
    tc, pool, bot_img_root, _ = client
    _seed_seller(SELLER_A, organization="ООО Фото", market="р-к Садовод")

    # 1) Mini App core_media product photo
    headers_a = _login(tc, SELLER_A)
    up_prod = tc.post(
        "/api/v1/products/photos",
        files={"file": ("prod.jpg", _tiny_image_bytes("JPEG"), "image/jpeg")},
        headers=headers_a,
    )
    assert up_prod.status_code == 201
    prod_media_url = up_prod.json()["photo_url"]
    pid_media = _insert_product(SELLER_A, name="Медиа товар", photo=prod_media_url, available=True)

    # 2) Bot img/* files via BOT_IMG_ROOT (jpg, png, webp)
    jpg_bytes = _tiny_image_bytes("JPEG")
    png_bytes = _tiny_image_bytes("PNG")
    webp_bytes = _tiny_image_bytes("WEBP")
    (bot_img_root / "img" / "bot_item.jpg").write_bytes(jpg_bytes)
    (bot_img_root / "img" / "sub").mkdir(parents=True, exist_ok=True)
    (bot_img_root / "img" / "sub" / "bot_item.png").write_bytes(png_bytes)
    (bot_img_root / "img" / "bot_item.webp").write_bytes(webp_bytes)

    pid_jpg = _insert_product(SELLER_A, name="Bot JPG", photo="img/bot_item.jpg", available=True)
    pid_png = _insert_product(SELLER_A, name="Bot PNG", photo="img/sub/bot_item.png", available=True)
    pid_webp = _insert_product(SELLER_A, name="Bot WEBP", photo="img/bot_item.webp", available=True)

    # Guest can fetch all of them with public Cache-Control
    tc.cookies.clear()
    for pid, expected_ct, expected_bytes in (
        (pid_media, "image/jpeg", None),
        (pid_jpg, "image/jpeg", jpg_bytes),
        (pid_png, "image/png", png_bytes),
        (pid_webp, "image/webp", webp_bytes),
    ):
        resp = tc.get(f"/api/v1/products/{pid}/photo")
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith(expected_ct)
        assert resp.headers.get("cache-control") == "public, max-age=300"
        if expected_bytes is not None:
            assert resp.content == expected_bytes

    # NEG: unavailable product returns 404 even if file exists
    pid_unavail = _insert_product(
        SELLER_A, name="Скрытый", photo="img/bot_item.jpg", available=False
    )
    assert tc.get(f"/api/v1/products/{pid_unavail}/photo").status_code == 404

    # NEG: missing product returns 404
    assert tc.get("/api/v1/products/999999999/photo").status_code == 404

    # SEC: path traversal, bad paths, external URL, and non-product core_media all return 404
    (bot_img_root / "secret.jpg").write_bytes(jpg_bytes)
    traversal_or_bad_paths = [
        "img/../../etc/passwd",
        "img/../secret.jpg",
        "../secret.jpg",
        "img\\bot_item.jpg",
        "/etc/passwd",
        "img/nonexistent.jpg",
        "img/bot_item.svg",
        "https://example.com/photo.jpg",
        f"/api/v1/products/photos/{uuid4()}",
        "/api/v1/products/photos/not-a-uuid",
    ]
    for bad_path in traversal_or_bad_paths:
        bad_pid = _insert_product(SELLER_A, name="Bad Photo", photo=bad_path, available=True)
        resp_bad = tc.get(f"/api/v1/products/{bad_pid}/photo")
        assert resp_bad.status_code == 404, f"Expected 404 for {bad_path!r}, got {resp_bad.status_code}"

    # SEC: seller location photo (namespace 'seller/') cannot be fetched via /products/{id}/photo
    headers_a2 = _login(tc, SELLER_A)
    up_loc = tc.post(
        "/api/v1/seller/location/photo",
        files={"file": ("loc.jpg", jpg_bytes, "image/jpeg")},
        headers=headers_a2,
    )
    assert up_loc.status_code == 200
    with psycopg.connect(_test_dsn()) as conn:
        seller_media_row = conn.execute(
            "SELECT id FROM core_media WHERE owner_user_id = %s AND starts_with(storage_key, 'seller/') LIMIT 1",
            (SELLER_A,),
        ).fetchone()
    assert seller_media_row is not None
    pid_wrong_ns = _insert_product(
        SELLER_A,
        name="Wrong Namespace",
        photo=f"/api/v1/products/photos/{seller_media_row[0]}",
        available=True,
    )
    tc.cookies.clear()
    assert tc.get(f"/api/v1/products/{pid_wrong_ns}/photo").status_code == 404

    # POS: safe data:image/png;base64,... legacy photo is decoded and served
    import base64
    b64_png = base64.b64encode(png_bytes).decode("ascii")
    pid_data_uri = _insert_product(
        SELLER_A, name="Legacy Data URI PNG", photo=f"data:image/png;base64,{b64_png}", available=True
    )
    resp_data_uri = tc.get(f"/api/v1/products/{pid_data_uri}/photo")
    assert resp_data_uri.status_code == 200
    assert resp_data_uri.headers["content-type"].startswith("image/png")
    assert resp_data_uri.headers.get("cache-control") == "public, max-age=300"
    assert resp_data_uri.content == png_bytes

    # SEC: unsafe SVG data URI and malformed base64 data URI return 404
    svg_b64 = base64.b64encode(b"<svg onload=alert(1)></svg>").decode("ascii")
    for bad_data_uri in (
        f"data:image/svg+xml;base64,{svg_b64}",
        "data:image/png;base64,!!!not-valid-base64!!!",
        "data:text/html;base64,PGgxPkhpPC9oMT4=",
    ):
        bad_data_pid = _insert_product(SELLER_A, name="Bad Data URI", photo=bad_data_uri, available=True)
        assert tc.get(f"/api/v1/products/{bad_data_pid}/photo").status_code == 404

    # SEC: null-byte path guard at operation level
    class _FakeRepo:
        def get_product(self, conn, product_id):
            return {"id": product_id, "available": True, "photo": "img/bot_item.jpg\x00.png"}

    with pool.connection() as conn:
        with pytest.raises(CoreError) as exc_info:
            get_public_product_photo_file(conn, product_id=1, repo=_FakeRepo())
        assert exc_info.value.status_code == 404
