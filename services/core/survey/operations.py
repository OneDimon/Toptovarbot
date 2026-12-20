from datetime import datetime, timedelta, timezone
import os
import secrets
from typing import Any

import psycopg

from core.errors import CoreError
from core.notifications import repository as notifications_repository
from core.survey import repository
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
)


SURVEY_RESPONSE_WINDOW_MINUTES = 30
_PHOTO_PLACEHOLDERS = {"none", "null", "нет", "не указано"}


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
    )


def create_survey(
    conn: psycopg.Connection[Any],
    *,
    buyer_id: int,
    payload: CreateSurveyRequest,
) -> SurveyResponse:
    photo_url = (payload.photo_url or "").strip()
    if not photo_url or photo_url.casefold() in _PHOTO_PLACEHOLDERS:
        raise CoreError("invalid_photo", "Фото товара обязательно", status_code=422)
    now = get_now()
    with conn.transaction():
        existing = repository.find_active_duplicate_survey(
            conn,
            buyer_id=buyer_id,
            category_id=payload.category_id,
            product_name=payload.product_name,
        )
        if existing is not None:
            assigned_count = repository.count_assignments(conn, existing["id"])
            return _to_survey_response(existing, assigned_count)

        result_hash = secrets.token_hex(16)
        survey_row = repository.insert_survey(
            conn,
            buyer_id=buyer_id,
            category_id=payload.category_id,
            category_name=payload.category_name,
            product_name=payload.product_name,
            photo_url=photo_url,
            status=payload.status,
            result_hash=result_hash,
            now=now,
        )
        assigned_count = 0
        if payload.status == "active":
            seller_ids = repository.find_matching_sellers(
                conn,
                category_id=payload.category_id,
                buyer_id=buyer_id,
                explicit_seller_ids=payload.seller_ids,
            )
            assigned_count = repository.create_assignments(
                conn,
                survey_id=survey_row["id"],
                seller_ids=seller_ids,
                now=now,
            )
            if seller_ids:
                for seller_id in seller_ids:
                    notifications_repository.insert_notification(
                        conn,
                        user_id=seller_id,
                        category="survey",
                        severity="info",
                        title="Новый онлайн-запрос покупателя",
                        body=f"{payload.product_name} — ответьте в течение {SURVEY_RESPONSE_WINDOW_MINUTES} минут",
                        action_url="/seller/requests",
                        action_label="Ответить",
                        payload={"survey_id": survey_row["id"]},
                    )
                    repository.enqueue_outbox_event(
                        conn,
                        event_type="survey.seller_assigned",
                        aggregate_id=str(survey_row["id"]),
                        payload={
                            "survey_id": survey_row["id"],
                            "seller_id": seller_id,
                            "product_name": payload.product_name,
                            "category_name": payload.category_name,
                        },
                        available_at=now,
                        now=now,
                    )
            repository.enqueue_outbox_event(
                conn,
                event_type="survey.intermediate_results",
                aggregate_id=str(survey_row["id"]),
                payload={"survey_id": survey_row["id"], "buyer_id": buyer_id},
                available_at=now + timedelta(minutes=15),
                now=now,
            )
            repository.enqueue_outbox_event(
                conn,
                event_type="survey.final_results",
                aggregate_id=str(survey_row["id"]),
                payload={"survey_id": survey_row["id"], "buyer_id": buyer_id},
                available_at=now + timedelta(minutes=30),
                now=now,
            )
        return _to_survey_response(survey_row, assigned_count)


def cancel_survey(
    conn: psycopg.Connection[Any],
    *,
    survey_id: int,
    buyer_id: int,
) -> SurveyResponse:
    now = get_now()
    with conn.transaction():
        survey = repository.get_survey_by_id(conn, survey_id)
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
        survey_created_at = survey["created_at"]
        if survey_created_at.tzinfo is None:
            survey_created_at = survey_created_at.replace(tzinfo=timezone.utc)
        expires_at = survey_created_at + timedelta(minutes=SURVEY_RESPONSE_WINDOW_MINUTES)
        if now >= expires_at or survey.get("final_notified_at") is not None:
            raise CoreError(
                "survey_expired",
                "Время ответа на запрос истекло (более 30 минут)",
                status_code=410,
            )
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
        expires_at = created_at_utc + timedelta(minutes=SURVEY_RESPONSE_WINDOW_MINUTES)
        is_expired = (now >= expires_at) or (r.get("final_notified_at") is not None)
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
            )
        )
    return BuyerSurveyHistoryResponse(total=total, items=items)


def process_survey_outbox(conn: psycopg.Connection[Any]) -> OutboxProcessResponse:
    now = get_now()
    events: list[dict[str, Any]] = []
    with conn.transaction():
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
    return OutboxProcessResponse(processed_count=len(events), events=events)
