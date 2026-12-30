from datetime import datetime, timedelta, timezone
import os
import secrets
from typing import Any

import psycopg

from core.errors import CoreError
from core.notifications import repository as notifications_repository
from core.survey import dispatch_queue, repository
from core.survey.dispatch import (
    SURVEY_RESPONSE_WINDOW_MINUTES,
    dispatch_due,
    dispatch_survey,
    opening_after,
    record_queue_notice,
)
from core.embeddings.backend import EmbedBusy, EmbedUnavailable
from core.embeddings.jobs import process_embed_jobs
from core.embeddings.queue import enqueue as enqueue_search_redis
from core.embeddings.search import enqueue_survey_search, find_sellers_by_vectors, pending_search_survey_ids
from core.survey.settings import get_survey_settings
from core.survey.schemas import (
    BuyerSurveyHistoryItem,
    BuyerSurveyHistoryResponse,
    CreateSurveyRequest,
    OutboxProcessResponse,
    SellerAssignmentItem,
    SellerRequestsCountResponse,
    SellerRespondRequest,
    SellerResponseOut,
    SurveyResponse,
    SurveyResultsResponse,
    SurveyWindowResponse,
)


_PHOTO_PLACEHOLDERS = {"none", "null", "нет", "не указано"}


def get_survey_window(conn: psycopg.Connection[Any]) -> SurveyWindowResponse:
    settings = get_survey_settings(conn)
    opening = opening_after(get_now(), settings)
    return SurveyWindowResponse(
        start_time=settings.start_time,
        end_time=settings.end_time,
        open=opening is None,
        next_open_at=opening,
    )


def get_now() -> datetime:
    if os.getenv("CORE_ENV") == "test":
        fake_now = os.getenv("CORE_FAKE_NOW", "").strip()
        if fake_now:
            dt = datetime.fromisoformat(fake_now.replace("Z", "+00:00"))
            return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc)


def _to_survey_response(row: dict[str, Any], assigned_count: int) -> SurveyResponse:
    return SurveyResponse(
        id=row["id"],
        buyer_id=row["buyer_id"],
        category_id=row.get("category_id"),
        category_name=row.get("category_name"),
        product_name=row["product_name"],
        photo_url=row.get("photo_url"),
        status=row["status"],
        result_hash=row["result_hash"],
        assigned_sellers_count=assigned_count,
        intermediate_notified_at=row.get("intermediate_notified_at"),
        final_notified_at=row.get("final_notified_at"),
        created_at=row["created_at"],
        scheduled_at=row.get("scheduled_at"),
    )


def _to_seller_response_out(row: dict[str, Any]) -> SellerResponseOut:
    return SellerResponseOut(
        id=row["id"],
        survey_id=row["survey_id"],
        assignment_id=row["assignment_id"],
        seller_id=row["seller_id"],
        seller_name=row.get("seller_name"),
        seller_organization=row.get("seller_organization"),
        seller_market=row.get("seller_market"),
        seller_address=row.get("seller_address"),
        response_type=row["response_type"],
        price=float(row["price"]) if row.get("price") is not None else None,
        quantity=row.get("quantity"),
        photo_url=row.get("photo_url"),
        analogs=row.get("analogs"),
        wait_days=row.get("wait_days"),
        comment=row.get("comment"),
        created_at=row["created_at"],
        from_cache=row.get("from_cache", False),
        expected_on=row.get("expected_on"),
    )


def create_survey(
    conn: psycopg.Connection[Any],
    *,
    buyer_id: int,
    payload: CreateSurveyRequest,
    send_queue_notice: bool = True,
) -> SurveyResponse:
    photo_url = (payload.photo_url or "").strip()
    if not photo_url or photo_url.casefold() in _PHOTO_PLACEHOLDERS:
        raise CoreError("invalid_photo", "Фото товара обязательно", status_code=422)
    now = get_now()
    with conn.transaction():
        repository.lock_survey_creation(conn, buyer_id)
        existing = repository.find_active_duplicate_survey(
            conn,
            buyer_id=buyer_id,
            category_id=payload.category_id,
            product_name=payload.product_name,
        )
        if existing is not None:
            assigned_count = repository.count_assignments(conn, existing["id"])
            return _to_survey_response(existing, assigned_count)

        settings = get_survey_settings(conn, lock=True) if payload.status == "active" else None
        scheduled_at = None
        seller_ids = []
        waiting_search = False
        if settings is not None:
            scheduled_at = opening_after(now, settings)
            try:
                seller_ids = repository.find_matching_sellers(
                    conn,
                    category_id=payload.category_id,
                    buyer_id=buyer_id,
                    explicit_seller_ids=payload.seller_ids,
                    product_name=payload.product_name,
                    category_name=payload.category_name,
                )
            except (EmbedBusy, EmbedUnavailable):
                seller_ids = []
                waiting_search = True
        survey_row = repository.insert_survey(
            conn,
            buyer_id=buyer_id,
            category_id=payload.category_id,
            category_name=payload.category_name,
            product_name=payload.product_name,
            photo_url=photo_url,
            status="queued" if scheduled_at is not None else payload.status,
            result_hash=secrets.token_hex(16),
            now=now,
            scheduled_at=scheduled_at,
            queued_seller_ids=seller_ids if scheduled_at is not None else None,
        )
        assigned_count = 0
        if waiting_search:
            enqueue_survey_search(conn, survey_row["id"])
        if scheduled_at is not None:
            record_queue_notice(conn, survey_row, now, send_telegram=send_queue_notice)
        elif settings is not None and not waiting_search:
            assigned_count = dispatch_survey(conn, survey_row, seller_ids, now, settings)
        response = _to_survey_response(survey_row, assigned_count)
        if waiting_search:
            enqueue_search_redis(survey_row["id"])
        return response


def cancel_survey(
    conn: psycopg.Connection[Any],
    *,
    survey_id: int,
    buyer_id: int,
) -> SurveyResponse:
    now = get_now()
    with conn.transaction():
        survey = repository.get_survey_by_id(conn, survey_id, for_update=True)
        if survey is None:
            raise CoreError("not_found", "Survey not found", status_code=404)
        if survey["buyer_id"] != buyer_id:
            raise CoreError("forbidden", "Forbidden", status_code=403)
        updated = repository.update_survey_status(
            conn, survey_id=survey_id, status="cancelled", now=now
        )
        assigned_count = repository.count_assignments(conn, survey_id)
        return _to_survey_response(updated, assigned_count)


def get_seller_requests(
    conn: psycopg.Connection[Any],
    *,
    seller_id: int,
    status: str | None = None,
    include_expired: bool = False,
) -> list[SellerAssignmentItem]:
    now = get_now()
    rows = repository.list_seller_assignments(conn, seller_id=seller_id, status=status)
    items: list[SellerAssignmentItem] = []
    for r in rows:
        survey_created_at = r.pop("survey_created_at", r["created_at"])
        if survey_created_at.tzinfo is None:
            survey_created_at = survey_created_at.replace(tzinfo=timezone.utc)
        final_notified_at = r.pop("final_notified_at", None)
        expires_at = survey_created_at + timedelta(minutes=SURVEY_RESPONSE_WINDOW_MINUTES)
        remaining_seconds = max(0, int((expires_at - now).total_seconds()))
        is_expired = (remaining_seconds <= 0) or (final_notified_at is not None)
        if status == "pending" and not include_expired and is_expired:
            continue
        items.append(
            SellerAssignmentItem(
                **r,
                expires_at=expires_at,
                remaining_seconds=remaining_seconds,
                is_expired=is_expired,
            )
        )
    return items


def get_seller_pending_count(
    conn: psycopg.Connection[Any],
    *,
    seller_id: int,
) -> SellerRequestsCountResponse:
    min_created_at = get_now() - timedelta(minutes=SURVEY_RESPONSE_WINDOW_MINUTES)
    return SellerRequestsCountResponse(
        pending_count=repository.count_active_pending_assignments(
            conn,
            seller_id=seller_id,
            min_created_at=min_created_at,
        )
    )


def respond_to_assignment(
    conn: psycopg.Connection[Any],
    *,
    assignment_id: int,
    seller_id: int,
    payload: SellerRespondRequest,
) -> SellerResponseOut:
    now = get_now()
    with conn.transaction():
        assignment = repository.get_assignment_by_id(conn, assignment_id)
        if assignment is None:
            raise CoreError("not_found", "Assignment not found", status_code=404)
        if assignment["seller_id"] != seller_id:
            raise CoreError("forbidden", "Forbidden", status_code=403)
        survey = repository.get_survey_by_id(conn, assignment["survey_id"])
        if survey is None or survey["status"] != "active":
            raise CoreError("survey_closed", "Опрос уже закрыт", status_code=409)
        survey_created_at = survey.get("dispatched_at") or survey["created_at"]
        if survey_created_at.tzinfo is None:
            survey_created_at = survey_created_at.replace(tzinfo=timezone.utc)
        expires_at = survey_created_at + timedelta(minutes=SURVEY_RESPONSE_WINDOW_MINUTES)
        if now >= expires_at or survey.get("final_notified_at") is not None:
            raise CoreError(
                "survey_expired",
                "Время ответа на запрос истекло (более 30 минут)",
                status_code=410,
            )
        if payload.expected_on is not None and payload.expected_on < now.astimezone(dispatch_queue.MOSCOW).date():
            raise CoreError("invalid_expected_on", "Дата ожидания уже прошла", status_code=422)
        analogs_data = (
            [a.model_dump() for a in payload.analogs]
            if payload.analogs is not None
            else None
        )
        row = repository.upsert_seller_response(
            conn,
            survey_id=assignment["survey_id"],
            assignment_id=assignment_id,
            seller_id=seller_id,
            response_type=payload.response_type,
            price=payload.price,
            quantity=payload.quantity,
            photo_url=payload.photo_url,
            analogs=analogs_data,
            wait_days=payload.wait_days,
            comment=payload.comment,
            now=now,
            expected_on=payload.expected_on,
        )
        return _to_seller_response_out(row)


def get_survey_results(
    conn: psycopg.Connection[Any],
    *,
    survey_id: int | None = None,
    result_hash: str | None = None,
    buyer_id: int | None = None,
) -> SurveyResultsResponse:
    if survey_id is not None:
        survey = repository.get_survey_by_id(conn, survey_id)
    elif result_hash is not None:
        survey = repository.get_survey_by_hash(conn, result_hash)
    else:
        survey = None

    if survey is None:
        raise CoreError("not_found", "Survey not found", status_code=404)
    if buyer_id is not None and survey["buyer_id"] != buyer_id:
        raise CoreError("forbidden", "Forbidden", status_code=403)

    total_assignments = repository.count_assignments(conn, survey["id"])
    responses = [
        _to_seller_response_out(r)
        for r in repository.list_survey_responses(conn, survey["id"])
    ]
    return SurveyResultsResponse(
        survey=_to_survey_response(survey, total_assignments),
        responses=responses,
        total_assignments=total_assignments,
        answered_count=len(responses),
    )


def get_buyer_surveys(
    conn: psycopg.Connection[Any],
    *,
    buyer_id: int,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> BuyerSurveyHistoryResponse:
    now = get_now()
    total, rows = repository.list_buyer_surveys(
        conn,
        buyer_id=buyer_id,
        status=status,
        limit=limit,
        offset=offset,
    )
    items: list[BuyerSurveyHistoryItem] = []
    for r in rows:
        created_at = r["created_at"]
        created_at_utc = (
            created_at
            if created_at.tzinfo is not None
            else created_at.replace(tzinfo=timezone.utc)
        )
        expires_at = None
        if r["status"] != "queued":
            dispatched_at = r.get("dispatched_at") or created_at_utc
            expires_at = dispatched_at + timedelta(minutes=SURVEY_RESPONSE_WINDOW_MINUTES)
        is_expired = expires_at is not None and (
            now >= expires_at or r.get("final_notified_at") is not None
        )
        items.append(
            BuyerSurveyHistoryItem(
                id=r["id"],
                category_id=r.get("category_id"),
                category_name=r.get("category_name"),
                product_name=r["product_name"],
                photo_url=r.get("photo_url"),
                status=r["status"],
                result_hash=r["result_hash"],
                assigned_sellers_count=int(r.get("assigned_sellers_count") or 0),
                answered_count=int(r.get("answered_count") or 0),
                created_at=created_at,
                expires_at=expires_at,
                is_expired=is_expired,
                scheduled_at=r.get("scheduled_at"),
            )
        )
    return BuyerSurveyHistoryResponse(total=total, items=items)


def process_survey_outbox(conn: psycopg.Connection[Any]) -> tuple[OutboxProcessResponse, list[int]]:
    now = get_now()
    events: list[dict[str, Any]] = []
    with conn.transaction():
        process_embed_jobs(conn, limit=20)
        _drain_survey_search_jobs(conn, now)
        settings = get_survey_settings(conn, lock=True)
        preferred_ids = (
            dispatch_queue.due_ids(now, settings.batch_size)
            if opening_after(now, settings) is None
            else []
        )
        dispatched_ids = dispatch_due(conn, now, settings, preferred_ids)
        finished_ids = repository.finished_queue_entries(conn, list(set(preferred_ids + dispatched_ids)))
        due = repository.fetch_due_survey_outbox(conn, now=now)
        for item in due:
            survey_id = int(item["aggregate_id"])
            survey = repository.get_survey_by_id(conn, survey_id)
            total_assignments = repository.count_assignments(conn, survey_id)
            answered_count = len(repository.list_survey_responses(conn, survey_id))

            if item["event_type"] == "survey.intermediate_results":
                repository.mark_survey_notified(
                    conn, survey_id=survey_id, kind="intermediate", now=now
                )
                if survey is not None:
                    notifications_repository.insert_notification(
                        conn,
                        user_id=survey["buyer_id"],
                        category="survey",
                        severity="info",
                        title="Промежуточные результаты опроса",
                        body=f"{survey['product_name']}: уже ответили {answered_count} из {total_assignments}",
                        action_url=f"/surveys/{survey_id}/results",
                        action_label="Смотреть ответы",
                        payload={"survey_id": survey_id, "event_type": "survey.intermediate_results"},
                    )
            elif item["event_type"] == "survey.final_results":
                repository.mark_survey_notified(
                    conn, survey_id=survey_id, kind="final", now=now
                )
                if survey is not None:
                    notifications_repository.insert_notification(
                        conn,
                        user_id=survey["buyer_id"],
                        category="survey",
                        severity="success",
                        title="Онлайн-опрос завершён",
                        body=f"{survey['product_name']}: получено ответов {answered_count} из {total_assignments}",
                        action_url=f"/surveys/{survey_id}/results",
                        action_label="Смотреть результаты",
                        payload={"survey_id": survey_id, "event_type": "survey.final_results"},
                    )

            repository.mark_outbox_processed(conn, outbox_id=item["id"], now=now)
            payload_data = item.get("payload") or {}
            events.append(
                {
                    "id": item["id"],
                    "event_type": item["event_type"],
                    "survey_id": survey_id,
                    "buyer_id": survey["buyer_id"] if survey is not None else payload_data.get("buyer_id"),
                    "product_name": survey["product_name"] if survey is not None else "",
                    "answered_count": answered_count,
                    "total_assignments": total_assignments,
                }
            )
    return OutboxProcessResponse(
        processed_count=len(events), events=events, dispatched_count=len(dispatched_ids)
    ), finished_ids


def _drain_survey_search_jobs(conn: psycopg.Connection[Any], now) -> None:
    settings = get_survey_settings(conn, lock=True)
    survey_ids = pending_search_survey_ids(conn)
    for survey_id in survey_ids:
        survey = repository.get_survey_by_id(conn, survey_id, for_update=True)
        if survey is None or survey["status"] in {"cancelled", "completed"}:
            conn.execute("DELETE FROM core_survey_search_jobs WHERE survey_id = %s", (survey_id,))
            continue
        try:
            seller_ids = find_sellers_by_vectors(
                conn,
                buyer_id=int(survey["buyer_id"]),
                product_name=survey["product_name"],
                category_id=survey.get("category_id"),
                category_name=survey.get("category_name"),
            )
        except (EmbedBusy, EmbedUnavailable):
            break
        if survey["status"] == "queued":
            conn.execute(
                "UPDATE core_surveys SET queued_seller_ids = %s, updated_at = %s WHERE id = %s",
                (seller_ids, now, survey_id),
            )
        elif survey["status"] == "active" and repository.count_assignments(conn, survey_id) == 0:
            dispatch_survey(conn, survey, seller_ids, now, settings)
        conn.execute("DELETE FROM core_survey_search_jobs WHERE survey_id = %s", (survey_id,))
