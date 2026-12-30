import logging
import os
from functools import lru_cache

from redis import Redis
from redis.exceptions import RedisError


QUEUE_KEY = "toptovar:surveys:vector-search"
logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _redis(url: str) -> Redis:
    return Redis.from_url(url, socket_connect_timeout=0.5, socket_timeout=0.5)


def _client() -> Redis | None:
    url = os.getenv("CORE_SURVEY_REDIS_URL")
    return _redis(url) if url else None


def enqueue(survey_id: int) -> None:
    try:
        client = _client()
        if client is not None:
            client.rpush(QUEUE_KEY, str(survey_id))
    except (RedisError, ValueError):
        logger.warning("Vector search Redis enqueue failed. The PostgreSQL queue will be used.")


def pop_ids(limit: int) -> list[int]:
    ids: list[int] = []
    try:
        client = _client()
        if client is None:
            return []
        for _ in range(limit):
            raw = client.lpop(QUEUE_KEY)
            if raw is None:
                break
            ids.append(int(raw))
    except (RedisError, ValueError):
        logger.warning("Vector search Redis read failed. The PostgreSQL queue will be used.")
    return ids
