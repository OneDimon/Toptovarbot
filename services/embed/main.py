import os
import threading

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from core.embeddings.backend import fake_embed
from core.embeddings.text import DIM, LIVE_MODEL_ID


MODEL_ID = os.getenv("CORE_EMBED_MODEL_ID", LIVE_MODEL_ID)
TOKEN = os.getenv("CORE_EMBED_TOKEN", "")
_SLOT = threading.Lock()
_encoder = None


class EmbedRequest(BaseModel):
    texts: list[str] = Field(min_length=1, max_length=16)


def _load_encoder():
    global _encoder
    if _encoder is not None:
        return _encoder
    backend = os.getenv("CORE_EMBED_BACKEND", "onnx").strip().lower()
    if backend == "fake":
        _encoder = "fake"
        return _encoder
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise RuntimeError("sentence-transformers is required for the live embedding model") from exc
    _encoder = SentenceTransformer(MODEL_ID)
    return _encoder


def _encode(texts: list[str]) -> list[list[float]]:
    encoder = _load_encoder()
    if encoder == "fake":
        return [fake_embed(text) for text in texts]
    vectors = encoder.encode(texts, normalize_embeddings=True)
    return [[float(value) for value in row] for row in vectors]


app = FastAPI(title="Toptovar Embed", version="0.1.0")


def _require_token(authorization: str | None) -> None:
    if not TOKEN:
        return
    expected = f"Bearer {TOKEN}"
    if authorization != expected:
        raise HTTPException(status_code=401, detail="unauthorized")


@app.get("/health")
def health() -> dict[str, object]:
    return {"status": "ok", "model_id": MODEL_ID, "dim": DIM, "busy": _SLOT.locked()}


@app.post("/embed")
def embed(payload: EmbedRequest, authorization: str | None = Header(default=None)) -> dict[str, object]:
    _require_token(authorization)
    if not _SLOT.acquire(blocking=False):
        raise HTTPException(status_code=503, detail="busy")
    try:
        vectors = _encode(payload.texts)
    finally:
        _SLOT.release()
    if any(len(vector) != DIM for vector in vectors):
        raise HTTPException(status_code=500, detail="unexpected dimension")
    return {"model_id": MODEL_ID, "dim": DIM, "vectors": vectors}
