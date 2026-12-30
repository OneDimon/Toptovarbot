import hashlib


DIM = 384
FAKE_MODEL_ID = "fake-hash-v1"
LIVE_MODEL_ID = "intfloat/multilingual-e5-small"


def passage_text(
    *,
    name: str | None,
    description: str | None,
    category: str | None,
    category_two: str | None,
    category_three: str | None,
) -> str:
    parts = [
        (name or "").strip(),
        (description or "").strip(),
        " / ".join(
            part.strip()
            for part in (category or "", category_two or "", category_three or "")
            if part and part.strip()
        ),
    ]
    body = ". ".join(part for part in parts if part)
    return f"passage: {body}".strip()


def query_text(*, product_name: str, category_path: str | None) -> str:
    name = (product_name or "").strip()
    path = (category_path or "").strip()
    body = f"{name}. {path}".strip(". ")
    return f"query: {body}".strip()


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def vector_literal(values: list[float]) -> str:
    return "[" + ",".join(f"{float(value):.8f}" for value in values) + "]"
