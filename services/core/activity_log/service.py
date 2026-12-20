from decimal import Decimal
import json
import logging
import re
from typing import Any

import psycopg
from psycopg import Connection
from psycopg.rows import dict_row

from core.activity_log.repository import insert_event
from core.config import get_settings

logger = logging.getLogger("toptovar.activity")

_SENSITIVE_KEY_FRAGMENTS = (
    "token",
    "secret",
    "password",
    "authorization",
    "cookie",
    "csrf",
    "init_data",
    "api_key",
)
_BOT_TOKEN_RE = re.compile(r"bot\d+:[A-Za-z0-9_-]+")
_BEARER_RE = re.compile(r"Bearer\s+[A-Za-z0-9._~+/-]+=*")


def _sanitize_value(value: Any) -> Any:
    if isinstance(value, dict):
        return _sanitize_metadata(value)
    if isinstance(value, list):
        return [_sanitize_value(item) for item in value]
    if isinstance(value, tuple):
        return [_sanitize_value(item) for item in value]
    if isinstance(value, str):
        masked = _BOT_TOKEN_RE.sub("[REDACTED]", value)
        return _BEARER_RE.sub("[REDACTED]", masked)
    return value


def _sanitize_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    if not metadata:
        return {}
    sanitized: dict[str, Any] = {}
    for raw_key, raw_value in metadata.items():
        key = str(raw_key)
        key_lower = key.lower()
        if any(fragment in key_lower for fragment in _SENSITIVE_KEY_FRAGMENTS):
            sanitized[key] = "[REDACTED]"
        else:
            sanitized[key] = _sanitize_value(raw_value)
    return sanitized


def record_activity_event(
    conn: Connection | None,
    *,
    event_category: str,
    event_name: str,
    status: str,
    actor_user_id: int | None = None,
    subject_user_id: int | None = None,
    amount_coins: Decimal | float | int | None = None,
    amount_rub: Decimal | float | int | None = None,
    balance_before: Decimal | float | int | None = None,
    balance_after: Decimal | float | int | None = None,
    entity_type: str | None = None,
    entity_id: str | int | None = None,
    idempotency_key: str | None = None,
    source: str = "api",
    metadata: dict[str, Any] | None = None,
    independent: bool = False,
) -> dict[str, Any] | None:
    clean_metadata = _sanitize_metadata(metadata)
    safe_idempotency_key = idempotency_key[:128] if idempotency_key else None
    safe_entity_id = str(entity_id)[:128] if entity_id is not None else None

    log_payload = {
        "event_category": event_category,
        "event_name": event_name,
        "status": status,
        "actor_user_id": actor_user_id,
        "subject_user_id": subject_user_id,
        "amount_coins": amount_coins,
        "amount_rub": amount_rub,
        "balance_before": balance_before,
        "balance_after": balance_after,
        "entity_type": entity_type,
        "entity_id": safe_entity_id,
        "idempotency_key": safe_idempotency_key,
        "source": source,
        "metadata": clean_metadata,
    }
    logger.info(json.dumps(log_payload, ensure_ascii=False, default=str))

    if independent:
        dsn: str | None = None
        if conn is not None:
            info = getattr(conn, "info", None)
            dsn = getattr(info, "dsn", None)
        if not dsn:
            dsn = get_settings().database_url
        try:
            with psycopg.connect(dsn, autocommit=True, row_factory=dict_row) as fresh_conn:
                return insert_event(
                    fresh_conn,
                    event_category=event_category,
                    event_name=event_name,
                    status=status,
                    actor_user_id=actor_user_id,
                    subject_user_id=subject_user_id,
                    amount_coins=amount_coins,
                    amount_rub=amount_rub,
                    balance_before=balance_before,
                    balance_after=balance_after,
                    entity_type=entity_type,
                    entity_id=safe_entity_id,
                    idempotency_key=safe_idempotency_key,
                    source=source,
                    metadata=clean_metadata,
                )
        except Exception as exc:
            logger.warning("Failed to persist independent activity event %s: %s", event_name, exc)
            return None

    if conn is None:
        return None

    return insert_event(
        conn,
        event_category=event_category,
        event_name=event_name,
        status=status,
        actor_user_id=actor_user_id,
        subject_user_id=subject_user_id,
        amount_coins=amount_coins,
        amount_rub=amount_rub,
        balance_before=balance_before,
        balance_after=balance_after,
        entity_type=entity_type,
        entity_id=safe_entity_id,
        idempotency_key=safe_idempotency_key,
        source=source,
        metadata=clean_metadata,
    )
