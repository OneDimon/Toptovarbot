import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timezone
from threading import Barrier
from uuid import uuid4

import psycopg
import pytest
from psycopg.rows import dict_row
from redis.exceptions import ConnectionError

from core.migrate import apply_migrations
from core.errors import CoreError
from core.survey import dispatch_queue, operations
from core.survey.repository import invalidate_product_response_cache
from core.survey.schemas import CreateSurveyRequest, SellerRespondRequest
from core.survey.settings import SurveySettings, get_survey_settings, save_survey_settings
from services.worker.outbox import OutboxWorker


def at(value: str) -> datetime:
    return datetime.fromisoformat(value).replace(tzinfo=timezone.utc)


@pytest.mark.parametrize(
    ("now", "opening"),
    [
        ("2026-12-23T02:59:59", "2026-12-23T03:00:00"),
        ("2026-12-23T03:00:00", None),
        ("2026-12-23T14:59:59", None),
        ("2026-12-23T15:00:00", "2026-12-24T03:00:00"),
        ("2026-12-23T20:30:00", "2026-12-24T03:00:00"),
    ],
)
def test_window_boundaries(now, opening):
    assert dispatch_queue.next_opening(at(now), time(6), time(18)) == (at(opening) if opening else None)


@pytest.fixture
def stand(monkeypatch):
    dsn = os.environ.get("CORE_TEST_DATABASE_URL", "postgresql://postgres@127.0.0.1:5432/toptovar_test")
    assert psycopg.conninfo.conninfo_to_dict(dsn).get("dbname") == "toptovar_test"
    apply_migrations(dsn)
    monkeypatch.setenv("CORE_ENV", "test")
    monkeypatch.delenv("CORE_SURVEY_REDIS_URL", raising=False)
    users = (998039001, 998039002, 998039003, 998039004)
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        previous = get_survey_settings(conn)
        for user in users:
            conn.execute("INSERT INTO users (user_id) VALUES (%s) ON CONFLICT DO NOTHING", (user,))
        save_survey_settings(
            conn, SurveySettings(start_time="06:00", end_time="18:00", cache_ttl_hours=72, batch_size=1)
        )
    try:
        yield dsn, users
    finally:
        with psycopg.connect(dsn, row_factory=dict_row) as conn:
            conn.execute("""
                DELETE FROM core_outbox WHERE aggregate_type = 'survey' AND aggregate_id IN
                    (SELECT id::text FROM core_surveys WHERE buyer_id = ANY(%s::bigint[]))
                """, (list(users),))
            conn.execute("DELETE FROM core_surveys WHERE buyer_id = ANY(%s::bigint[])", (list(users),))
            conn.execute(
                "DELETE FROM user_notifications WHERE user_id = ANY(%s::bigint[]) AND category = 'survey'",
                (list(users),),
            )
            save_survey_settings(conn, previous)


def make_survey(conn, buyer, seller, name, category=9039):
    return operations.create_survey(
        conn, buyer_id=buyer,
        payload=CreateSurveyRequest(
            category_id=category, product_name=name, photo_url=f"https://example.test/{uuid4()}.jpg",
            seller_ids=[seller],
        ),
    )


def test_queued_history_notifications_and_redis_fallback(stand, monkeypatch):
    dsn, (buyer, second_buyer, seller, _) = stand
    monkeypatch.setenv("CORE_FAKE_NOW", "2026-12-23T20:30:00+00:00")
    name = f"Подшипник '{uuid4()}"
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        queued = make_survey(conn, buyer, seller, name)
        assert make_survey(conn, buyer, seller, name).id == queued.id
        second = make_survey(conn, second_buyer, seller, name)
        assert queued.status == "queued" and queued.scheduled_at == at("2026-12-24T03:00:00")
        assert not operations.get_seller_requests(conn, seller_id=seller)
        history = operations.get_buyer_surveys(conn, buyer_id=buyer)
        assert history.items[0].scheduled_at == queued.scheduled_at
        assert history.items[0].expires_at is None and not history.items[0].is_expired
        note = conn.execute(
            "SELECT title, body, payload FROM user_notifications WHERE user_id = %s ORDER BY id DESC",
            (buyer,),
        ).fetchone()
        event = conn.execute(
            "SELECT event_type, payload FROM core_outbox WHERE aggregate_id = %s AND aggregate_type = 'survey'",
            (str(queued.id),),
        ).fetchone()
        assert event["event_type"] == "survey.queued"
        assert note["payload"]["scheduled_at"] == event["payload"]["scheduled_at"]
        worker = OutboxWorker()
        monkeypatch.setattr(worker, "_send_tg_message_with_markup", lambda *args: args)
        recipient, text, _ = worker.deliver_event(event)
        assert recipient == buyer and "06:00 МСК" in text
        assert operations.process_survey_outbox(conn)[0].dispatched_count == 0

    class OfflineRedis:
        def zrangebyscore(self, *args, **kwargs):
            raise ConnectionError("offline")

    monkeypatch.setattr(dispatch_queue, "_client", OfflineRedis)
    monkeypatch.setenv("CORE_FAKE_NOW", "2026-12-24T03:00:00+00:00")
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        assert operations.process_survey_outbox(conn)[0].dispatched_count == 1
        first = operations.get_seller_requests(conn, seller_id=seller)
        assert [request.survey_id for request in first] == [queued.id]
        assert first[0].remaining_seconds == 1800
        assert operations.process_survey_outbox(conn)[0].dispatched_count == 1
        assert operations.process_survey_outbox(conn)[0].dispatched_count == 0
        assert {row.survey_id for row in operations.get_seller_requests(conn, seller_id=seller)} == {
            queued.id, second.id,
        }


def test_parallel_dispatch_creates_one_assignment_and_event(stand, monkeypatch):
    dsn, (buyer, _, seller, _) = stand
    monkeypatch.setenv("CORE_FAKE_NOW", "2026-12-23T20:30:00+00:00")
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        survey = make_survey(conn, buyer, seller, str(uuid4()))
    monkeypatch.setenv("CORE_FAKE_NOW", "2026-12-24T03:00:00+00:00")
    barrier = Barrier(2)

    def worker():
        with psycopg.connect(dsn, row_factory=dict_row) as conn:
            barrier.wait(timeout=5)
            return operations.process_survey_outbox(conn)[0].dispatched_count

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert sorted(executor.map(lambda _: worker(), range(2))) == [0, 1]
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        assert len(operations.get_seller_requests(conn, seller_id=seller)) == 1
        events = conn.execute(
            """SELECT COUNT(*) AS count FROM core_outbox
               WHERE aggregate_type = 'survey' AND aggregate_id = %s AND event_type = 'survey.seller_assigned'""",
            (str(survey.id),),
        ).fetchone()
        assert events["count"] == 1


def test_cache_reuse_is_per_seller_and_category_and_expires_at_original_ttl(stand, monkeypatch):
    dsn, (buyer, second_buyer, seller, other_seller) = stand
    name = f"  Деталь {uuid4()}"
    monkeypatch.setenv("CORE_FAKE_NOW", "2026-12-23T10:00:00+00:00")
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        initial = make_survey(conn, buyer, seller, name)
        assignment = operations.get_seller_requests(conn, seller_id=seller)[0]
        operations.respond_to_assignment(
            conn, assignment_id=assignment.assignment_id, seller_id=seller,
            payload=SellerRespondRequest(response_type="waiting", wait_days=5, comment="private"),
        )
        assert operations.get_survey_results(conn, survey_id=initial.id).answered_count == 1
        monkeypatch.setenv("CORE_FAKE_NOW", "2026-12-26T09:59:59+00:00")
        cached = make_survey(conn, second_buyer, seller, name.strip().upper())
        cached_result = operations.get_survey_results(conn, survey_id=cached.id)
        response = cached_result.responses[0]
        assert response.from_cache and response.comment is None and response.wait_days == 2
        assert cached_result.survey.assigned_sellers_count == 1
        assert not [
            request for request in operations.get_seller_requests(conn, seller_id=seller, status="pending")
            if request.survey_id == cached.id
        ]
        different_category = make_survey(conn, second_buyer, seller, name, category=9040)
        different_seller = make_survey(conn, buyer, other_seller, name.strip())
        assert operations.get_survey_results(conn, survey_id=different_category.id).answered_count == 0
        assert operations.get_survey_results(conn, survey_id=different_seller.id).answered_count == 0
        monkeypatch.setenv("CORE_FAKE_NOW", "2026-12-26T10:00:01+00:00")
        expired = make_survey(conn, other_seller, seller, name.strip().upper())
        assert operations.get_survey_results(conn, survey_id=expired.id).answered_count == 0


def test_survey_expected_date_stays_in_response_cache_until_product_status_changes(stand, monkeypatch):
    dsn, (buyer, second_buyer, seller, third_buyer) = stand
    category = str(uuid4())
    name = f"Деталь {uuid4()}"
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        category_id = conn.execute(
            """
            INSERT INTO categories_product (category_one, category_two, category_three)
            VALUES (%s, 'Детали', %s) RETURNING id
            """,
            (category, category),
        ).fetchone()["id"]
        product = conn.execute(
            """
            INSERT INTO product (user_id, name, category, category_two, category_three, available)
            VALUES (%s, %s, %s, 'Детали', %s, TRUE)
            RETURNING id, user_id, name, category, category_two, category_three
            """,
            (seller, name, category, category),
        ).fetchone()
        try:
            monkeypatch.setenv("CORE_FAKE_NOW", "2026-12-22T10:00:00+00:00")
            initial = make_survey(conn, buyer, seller, name, category=category_id)
            assignment = operations.get_seller_requests(conn, seller_id=seller)[0]
            with pytest.raises(CoreError) as exc:
                operations.respond_to_assignment(
                    conn, assignment_id=assignment.assignment_id, seller_id=seller,
                    payload=SellerRespondRequest(response_type="out_of_stock", expected_on="2026-12-21"),
                )
            assert exc.value.status_code == 422
            assert operations.get_survey_results(conn, survey_id=initial.id).answered_count == 0
            operations.respond_to_assignment(
                conn, assignment_id=assignment.assignment_id, seller_id=seller,
                payload=SellerRespondRequest(response_type="out_of_stock", expected_on="2026-12-24"),
            )
            assert conn.execute("SELECT available FROM product WHERE id = %s", (product["id"],)).fetchone()["available"]
            cached = make_survey(conn, second_buyer, seller, name, category=category_id)
            cached_answer = operations.get_survey_results(conn, survey_id=cached.id).responses[0]
            assert cached_answer.from_cache and cached_answer.expected_on.isoformat() == "2026-12-24"
            invalidate_product_response_cache(conn, product)
            fresh = make_survey(conn, third_buyer, seller, name, category=category_id)
            assert operations.get_survey_results(conn, survey_id=fresh.id).answered_count == 0
            assert operations.get_survey_results(conn, survey_id=initial.id).answered_count == 1
        finally:
            conn.execute("DELETE FROM core_survey_cache_invalidations WHERE category_id = %s", (category_id,))
            conn.execute("DELETE FROM product WHERE id = %s", (product["id"],))
            conn.execute("DELETE FROM categories_product WHERE id = %s", (category_id,))
