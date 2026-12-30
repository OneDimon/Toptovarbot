from datetime import datetime, time, timedelta
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from core.notifications import repository as notifications
from core.survey import dispatch_queue, repository
from core.survey.settings import SurveySettings


SURVEY_RESPONSE_WINDOW_MINUTES = 30


def opening_after(now: datetime, settings: SurveySettings) -> datetime | None:
    return dispatch_queue.next_opening(
        now, time.fromisoformat(settings.start_time), time.fromisoformat(settings.end_time)
    )


def record_queue_notice(
    conn: psycopg.Connection[Any], survey: dict[str, Any], now: datetime, *, send_telegram: bool
) -> None:
    scheduled = survey["scheduled_at"].astimezone(dispatch_queue.MOSCOW)
    title = "Опрос запланирован"
    body = f"{survey['product_name']} — начнём рассылку {scheduled:%d.%m в %H:%M} МСК"
    survey_id = survey["id"]
    payload = {"survey_id": survey_id, "scheduled_at": survey["scheduled_at"].isoformat()}
    notifications.insert_notification(
        conn,
        user_id=survey["buyer_id"],
        category="survey",
        severity="info",
        title=title,
        body=body,
        action_url=f"/surveys/{survey_id}/results",
        action_label="Смотреть опрос",
        payload=payload,
    )
    if send_telegram:
        repository.enqueue_outbox_event(
            conn,
            event_type="survey.queued",
            aggregate_id=str(survey_id),
            payload={**payload, "buyer_id": survey["buyer_id"], "title": title, "body": body},
            available_at=now,
            now=now,
        )


def _apply_cached_response(
    conn: psycopg.Connection[Any],
    survey_id: int,
    seller_id: int,
    cached: dict[str, Any] | None,
    now: datetime,
) -> bool:
    if not cached or cached["response_type"] not in ("out_of_stock", "waiting"):
        return False
    expected_on = cached["expected_on"]
    wait_days = None
    if cached["response_type"] == "waiting" and expected_on is None:
        answered_on = cached["answered_at"].astimezone(dispatch_queue.MOSCOW).date()
        expected_on = answered_on + timedelta(days=cached["wait_days"] or 0)
    if expected_on is not None:
        wait_days = (expected_on - now.astimezone(dispatch_queue.MOSCOW).date()).days
        if wait_days < 0:
            return False
    assignment = conn.execute(
        "SELECT id FROM core_survey_assignments WHERE survey_id = %s AND seller_id = %s",
        (survey_id, seller_id),
    ).fetchone()
    repository.upsert_seller_response(
        conn,
        survey_id=survey_id,
        assignment_id=assignment["id"],
        seller_id=seller_id,
        response_type=cached["response_type"],
        price=None,
        quantity=None,
        photo_url=None,
        analogs=None,
        wait_days=wait_days,
        comment=None,
        now=now,
        from_cache=True,
        expected_on=expected_on,
    )
    return True


def dispatch_survey(
    conn: psycopg.Connection[Any],
    survey: dict[str, Any],
    seller_ids: list[int],
    now: datetime,
    settings: SurveySettings,
) -> int:
    survey_id = survey["id"]
    assigned_count = repository.create_assignments(conn, survey_id=survey_id, seller_ids=seller_ids, now=now)
    cached_responses = repository.recent_seller_responses(
        conn, survey, seller_ids, now - timedelta(hours=settings.cache_ttl_hours)
    )
    for seller_id in seller_ids:
        if _apply_cached_response(conn, survey_id, seller_id, cached_responses.get(seller_id), now):
            continue
        notifications.insert_notification(
            conn,
            user_id=seller_id,
            category="survey",
            severity="info",
            title="Новый онлайн-запрос покупателя",
            body=f"{survey['product_name']} — ответьте в течение {SURVEY_RESPONSE_WINDOW_MINUTES} минут",
            action_url="/seller/requests",
            action_label="Ответить",
            payload={"survey_id": survey_id},
        )
        repository.enqueue_outbox_event(
            conn,
            event_type="survey.seller_assigned",
            aggregate_id=str(survey_id),
            payload={
                "survey_id": survey_id,
                "seller_id": seller_id,
                "product_name": survey["product_name"],
                "category_name": survey["category_name"],
            },
            available_at=now,
            now=now,
        )
    for kind, minutes in (("intermediate", 15), ("final", SURVEY_RESPONSE_WINDOW_MINUTES)):
        repository.enqueue_outbox_event(
            conn,
            event_type=f"survey.{kind}_results",
            aggregate_id=str(survey_id),
            payload={"survey_id": survey_id, "buyer_id": survey["buyer_id"]},
            available_at=now + timedelta(minutes=minutes),
            now=now,
        )
    return assigned_count


def dispatch_due(
    conn: psycopg.Connection[Any], now: datetime, settings: SurveySettings, preferred_ids: list[int]
) -> list[int]:
    if opening_after(now, settings) is not None:
        return []
    surveys = repository.lock_due_surveys(
        conn, now=now, limit=settings.batch_size, preferred_ids=preferred_ids
    )
    for survey in surveys:
        repository.mark_dispatched(conn, survey["id"], now)
        dispatch_survey(conn, survey, survey["queued_seller_ids"] or [], now, settings)
    return [survey["id"] for survey in surveys]


def reschedule_queued(
    conn: psycopg.Connection[Any], now: datetime, settings: SurveySettings
) -> tuple[datetime, list[int]]:
    scheduled_at = opening_after(now, settings) or now
    rows = conn.execute(
        """
        UPDATE core_surveys SET scheduled_at = %s, updated_at = %s
        WHERE status = 'queued' AND scheduled_at IS DISTINCT FROM %s
        RETURNING id, buyer_id, product_name
        """,
        (scheduled_at, now, scheduled_at),
    ).fetchall()
    scheduled = scheduled_at.astimezone(dispatch_queue.MOSCOW)
    for row in rows:
        body = f"{row['product_name']} — начнём рассылку {scheduled:%d.%m в %H:%M} МСК"
        fields = Jsonb({"scheduled_at": scheduled_at.isoformat()})
        conn.execute(
            """UPDATE user_notifications SET body = %s, payload = payload || %s
               WHERE user_id = %s AND category = 'survey'
                 AND payload @> %s AND payload ? 'scheduled_at'""",
            (body, fields, row["buyer_id"], Jsonb({"survey_id": row["id"]})),
        )
        conn.execute(
            """UPDATE core_outbox SET payload = payload || %s
               WHERE aggregate_type = 'survey' AND aggregate_id = %s
                 AND event_type = 'survey.queued' AND status = 'pending'""",
            (Jsonb({"scheduled_at": scheduled_at.isoformat(), "body": body}), str(row["id"])),
        )
    return scheduled_at, [row["id"] for row in rows]
