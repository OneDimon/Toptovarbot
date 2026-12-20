from datetime import datetime, timedelta, timezone
import os
import secrets
from typing import Any

import psycopg

from core.errors import CoreError
from core.survey import repository
from core.survey.schemas import (
    CreateSurveyRequest,
    OutboxProcessResponse,
    SellerAssignmentItem,
    SellerRespondRequest,
    SellerResponseOut,
    SurveyResponse,
    SurveyResultsResponse,
)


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
) -> list[SellerAssignmentItem]:
    rows = repository.list_seller_assignments(conn, seller_id=seller_id, status=status)
    return [SellerAssignmentItem(**r) for r in rows]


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


def process_survey_outbox(conn: psycopg.Connection[Any]) -> OutboxProcessResponse:
    now = get_now()
    events: list[dict[str, Any]] = []
    with conn.transaction():
        due = repository.fetch_due_survey_outbox(conn, now=now)
        for item in due:
            survey_id = int(item["aggregate_id"])
            if item["event_type"] == "survey.intermediate_results":
                repository.mark_survey_notified(
                    conn, survey_id=survey_id, kind="intermediate", now=now
                )
            elif item["event_type"] == "survey.final_results":
                repository.mark_survey_notified(
                    conn, survey_id=survey_id, kind="final", now=now
                )
            repository.mark_outbox_processed(conn, outbox_id=item["id"], now=now)
            events.append(
                {
                    "id": item["id"],
                    "event_type": item["event_type"],
                    "survey_id": survey_id,
                }
            )
    return OutboxProcessResponse(processed_count=len(events), events=events)
