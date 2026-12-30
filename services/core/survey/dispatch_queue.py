import logging
import os
from datetime import datetime, time, timedelta, timezone
from functools import lru_cache

from redis import Redis
from redis.exceptions import RedisError


MOSCOW = timezone(timedelta(hours=3))
QUEUE_KEY = "toptovar:surveys:dispatch"
logger = logging.getLogger(__name__)


def next_opening(now: datetime, start: time, end: time) -> datetime | None:
    local = now.astimezone(MOSCOW)
    if start <= local.time() < end:
        return None
    day = local.date() + timedelta(days=local.time() >= end)
    return datetime.combine(day, start, tzinfo=MOSCOW).astimezone(timezone.utc)


@lru_cache(maxsize=1)
def _redis(url: str) -> Redis:
    return Redis.from_url(url, socket_connect_timeout=0.5, socket_timeout=0.5)


def _client() -> Redis | None:
    url = os.getenv("CORE_SURVEY_REDIS_URL")
    return _redis(url) if url else None


def enqueue(survey_id: int, scheduled_at: datetime) -> None:
    enqueue_many([survey_id], scheduled_at)


def enqueue_many(survey_ids: list[int], scheduled_at: datetime) -> None:
    if not survey_ids:
        return
    try:
        client = _client()
        if client is not None:
            client.zadd(QUEUE_KEY, {str(survey_id): scheduled_at.timestamp() for survey_id in survey_ids})
    except (RedisError, ValueError):
        logger.warning("Survey Redis enqueue failed. The PostgreSQL queue will be used.")


def due_ids(now: datetime, limit: int) -> list[int]:
    try:
        client = _client()
        if client is not None:
            members = client.zrangebyscore(QUEUE_KEY, "-inf", now.timestamp(), start=0, num=limit)
            return [int(member) for member in members]
    except (RedisError, ValueError):
        logger.warning("Survey Redis read failed. The PostgreSQL queue will be used.")
    return []


def remove(survey_ids: list[int]) -> None:
    if not survey_ids:
        return
    try:
        client = _client()
        if client is not None:
            client.zrem(QUEUE_KEY, *map(str, survey_ids))
    except (RedisError, ValueError):
        logger.warning("Survey Redis cleanup failed. PostgreSQL already recorded dispatch.")
