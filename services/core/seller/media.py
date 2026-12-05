import hashlib
import io
import os
from pathlib import Path
from uuid import UUID, uuid4

from PIL import Image, UnidentifiedImageError

from core.errors import CoreError

MAX_PHOTO_BYTES = 10 * 1024 * 1024  # 10 MB

_ALLOWED_FORMATS = {
    "JPEG": ("image/jpeg", "jpg"),
    "PNG": ("image/png", "png"),
    "WEBP": ("image/webp", "webp"),
}


def _detect_signature(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "WEBP"
    return None


def _looks_like_svg_or_html(data: bytes, content_type: str | None) -> bool:
    if content_type:
        ct = content_type.lower()
        if "svg" in ct or "html" in ct or "xml" in ct:
            return True
    head = data[:512].lstrip().lower()
    return (
        head.startswith(b"<svg")
        or head.startswith(b"<?xml")
        or head.startswith(b"<!doctype html")
        or head.startswith(b"<html")
        or b"<svg" in head
    )


def validate_and_reencode_image(
    raw_bytes: bytes,
    declared_content_type: str | None = None,
) -> tuple[bytes, str, str]:
    """Validate image by magic bytes, reject SVG/HTML, and re-encode via Pillow."""
    if not raw_bytes:
        raise CoreError("empty_file", "Uploaded file is empty", status_code=400)

    if len(raw_bytes) > MAX_PHOTO_BYTES:
        raise CoreError(
            "file_too_large",
            "Image exceeds 10 MB limit",
            status_code=413,
            details={"max_bytes": MAX_PHOTO_BYTES},
        )

    if _looks_like_svg_or_html(raw_bytes, declared_content_type):
        raise CoreError(
            "unsupported_media_type",
            "SVG and HTML files are not allowed",
            status_code=400,
        )

    sig_format = _detect_signature(raw_bytes)
    if sig_format is None:
        raise CoreError(
            "unsupported_media_type",
            "Only JPEG, PNG, and WEBP images are allowed",
            status_code=400,
        )

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img.verify()
        with Image.open(io.BytesIO(raw_bytes)) as img:
            fmt = img.format
            if fmt != sig_format or fmt not in _ALLOWED_FORMATS:
                raise CoreError(
                    "unsupported_media_type",
                    "Image format mismatch or unsupported",
                    status_code=400,
                )
            if fmt == "JPEG" and img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            elif fmt in ("PNG", "WEBP") and img.mode not in ("RGB", "RGBA", "L", "LA"):
                img = img.convert("RGBA")

            out = io.BytesIO()
            img.save(out, format=fmt)
            reencoded = out.getvalue()
    except CoreError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise CoreError(
            "invalid_image",
            "Corrupted or invalid image file",
            status_code=400,
        ) from exc

    content_type, ext = _ALLOWED_FORMATS[sig_format]
    return reencoded, content_type, ext


def store_media_bytes(
    conn,
    *,
    owner_user_id: int,
    raw_bytes: bytes,
    declared_content_type: str | None = None,
    namespace: str = "seller",
) -> dict:
    """Validate, re-encode, persist to disk, and insert into core_media."""
    reencoded, content_type, ext = validate_and_reencode_image(
        raw_bytes,
        declared_content_type=declared_content_type,
    )
    media_id: UUID = uuid4()
    sha256 = hashlib.sha256(reencoded).hexdigest()
    size_bytes = len(reencoded)
    storage_key = f"{namespace}/{owner_user_id}/{media_id}.{ext}"

    media_root = Path(os.getenv("CORE_MEDIA_DIR", "/tmp/toptovar_media"))
    target_path = media_root / storage_key
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_bytes(reencoded)

    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO core_media (id, owner_user_id, storage_key, content_type, size_bytes, sha256)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (media_id, owner_user_id, storage_key, content_type, size_bytes, sha256),
        )

    return {
        "id": media_id,
        "content_type": content_type,
        "size_bytes": size_bytes,
        "sha256": sha256,
        "storage_key": storage_key,
    }
