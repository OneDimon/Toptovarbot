from __future__ import annotations

import hashlib
import math
import os
import re
import threading
from typing import Iterable

import httpx

from core.embeddings.text import DIM, FAKE_MODEL_ID, LIVE_MODEL_ID


class EmbedBusy(Exception):
    """The embedding model slot is occupied."""


class EmbedUnavailable(Exception):
    """The embedding model cannot serve the request."""


_TOKEN_RE = re.compile(r"[0-9A-Za-zА-Яа-яЁё]+")
_SLOT = threading.Lock()


def current_model_id() -> str:
    if _use_fake():
        return FAKE_MODEL_ID
    return os.getenv("CORE_EMBED_MODEL_ID", LIVE_MODEL_ID)


def _use_fake() -> bool:
    backend = os.getenv("CORE_EMBED_BACKEND", "").strip().lower()
    if backend == "fake":
        return True
    if backend == "http":
        return False
    return os.getenv("CORE_ENV") == "test" and not os.getenv("CORE_EMBED_URL")


def _force_busy() -> bool:
    return os.getenv("CORE_EMBED_FORCE_BUSY", "").strip() in {"1", "true", "yes"}


def fake_embed(text: str) -> list[float]:
    vec = [0.0] * DIM
    tokens = _TOKEN_RE.findall((text or "").casefold()) or ["empty"]
    for token in tokens:
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        for offset in range(0, 16, 2):
            idx = int.from_bytes(digest[offset : offset + 2], "little") % DIM
            sign = 1.0 if digest[offset] % 2 == 0 else -1.0
            vec[idx] += sign
    compact = "".join(tokens)
    for index in range(max(0, len(compact) - 2)):
        gram = compact[index : index + 3]
        digest = hashlib.sha256(gram.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:2], "little") % DIM
        vec[idx] += 0.35
    norm = math.sqrt(sum(value * value for value in vec)) or 1.0
    return [value / norm for value in vec]


def _http_embed(texts: list[str]) -> list[list[float]]:
    url = (os.getenv("CORE_EMBED_URL") or "").rstrip("/")
    if not url:
        raise EmbedUnavailable("CORE_EMBED_URL is not set")
    token = os.getenv("CORE_EMBED_TOKEN", "")
    timeout = float(os.getenv("CORE_EMBED_TIMEOUT", "2.5"))
    try:
        response = httpx.post(
            f"{url}/embed",
            json={"texts": texts},
            headers={"Authorization": f"Bearer {token}"} if token else {},
            timeout=timeout,
        )
    except httpx.TimeoutException as exc:
        raise EmbedBusy("embedding model timed out") from exc
    except httpx.HTTPError as exc:
        raise EmbedUnavailable("embedding model is unreachable") from exc
    if response.status_code == 503:
        raise EmbedBusy("embedding model is busy")
    if response.status_code >= 400:
        raise EmbedUnavailable(f"embedding model returned {response.status_code}")
    payload = response.json()
    vectors = payload.get("vectors")
    if not isinstance(vectors, list) or len(vectors) != len(texts):
        raise EmbedUnavailable("embedding model returned an invalid payload")
    parsed: list[list[float]] = []
    for vector in vectors:
        if not isinstance(vector, list) or len(vector) != DIM:
            raise EmbedUnavailable("embedding model returned a vector of unexpected size")
        parsed.append([float(value) for value in vector])
    return parsed


def embed_texts(texts: Iterable[str]) -> list[list[float]]:
    items = [str(text) for text in texts]
    if not items:
        return []
    if _force_busy():
        raise EmbedBusy("embedding model is busy")
    acquired = _SLOT.acquire(blocking=False)
    if not acquired:
        raise EmbedBusy("embedding model is busy")
    try:
        if _use_fake():
            return [fake_embed(text) for text in items]
        return _http_embed(items)
    finally:
        _SLOT.release()


def embed_one(text: str) -> list[float]:
    return embed_texts([text])[0]
