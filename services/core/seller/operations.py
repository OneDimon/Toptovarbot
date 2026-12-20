import hashlib
import os
from pathlib import Path, PurePosixPath
import re

from core.errors import CoreError
from core.seller import media, repository
from core.seller.schemas import (
    ContactCreateRequest,
    ContactResponse,
    ContactUpdateRequest,
    LocationPayload,
    LocationResponse,
    MediaUploadResponse,
    OrganizationResponse,
    OrganizationUpdateRequest,
    SellerProfileResponse,
)

_TG_RE = re.compile(r"^(?:https?://t\.me/[A-Za-z0-9_]{3,}|t\.me/[A-Za-z0-9_]{3,}|@[A-Za-z0-9_]{3,})$")
_WA_LINK_RE = re.compile(r"^(?:https?://)?wa\.me/\+?\d{7,15}$")
_WA_PHONE_RE = re.compile(r"^\+?\d[\d\s\-()]{6,18}\d$")
_VK_RE = re.compile(r"^(?:https?://)?(?:m\.)?vk\.com/[A-Za-z0-9_.]{2,}$")


def validate_contact_value(contacts_type: str, value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise CoreError("invalid_contact", "Contact value cannot be empty", status_code=422)

    if contacts_type == "telegram":
        if not _TG_RE.match(cleaned):
            raise CoreError(
                "invalid_contact_format",
                "Telegram contact must be @username or https://t.me/username",
                status_code=422,
            )
    elif contacts_type == "whatsapp_link":
        if not (_WA_LINK_RE.match(cleaned) or _WA_PHONE_RE.match(cleaned)):
            raise CoreError(
                "invalid_contact_format",
                "WhatsApp contact must be a valid phone number or wa.me link",
                status_code=422,
            )
    elif contacts_type == "admin_vk_link":
        if not _VK_RE.match(cleaned):
            raise CoreError(
                "invalid_contact_format",
                "VK contact must be a valid vk.com link",
                status_code=422,
            )
    else:
        raise CoreError(
            "invalid_contact_type",
            "Unsupported contact type",
            status_code=422,
        )
    return cleaned


def assert_owner(actor_user_id: int, target_user_id: int) -> None:
    if actor_user_id != target_user_id:
        raise CoreError("forbidden", "Forbidden", status_code=403)


def get_seller_profile(conn, user_id: int) -> SellerProfileResponse:
    org = repository.get_organization(conn, user_id)
    loc = repository.get_location(conn, user_id)
    contacts = repository.list_contacts(conn, user_id)
    return SellerProfileResponse(
        user_id=user_id,
        organization=org,
        location=LocationResponse(**loc) if loc else None,
        contacts=[ContactResponse(**c) for c in contacts],
    )


def save_location(conn, user_id: int, payload: LocationPayload) -> LocationResponse:
    row = repository.upsert_location(
        conn,
        user_id,
        name_of_place=payload.name_of_place,
        sector=payload.sector,
        building=payload.building,
        floar=payload.floar,
        line=payload.line,
        place=payload.place,
        address=payload.address,
        photo=payload.photo,
    )
    return LocationResponse(**row)


_IMG_EXT_CONTENT_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


def _resolve_safe_img_path(photo: str | None) -> tuple[Path, str] | None:
    cleaned = (photo or "").strip()
    if not cleaned or "\\" in cleaned or "\x00" in cleaned:
        return None
    pure = PurePosixPath(cleaned)
    if (
        pure.is_absolute()
        or len(pure.parts) < 2
        or pure.parts[0] != "img"
        or any(part in ("", ".", "..") for part in pure.parts)
    ):
        return None
    content_type = _IMG_EXT_CONTENT_TYPES.get(pure.suffix.lower())
    if content_type is None or not pure.stem or pure.name.startswith("."):
        return None

    rel_path = Path(*pure.parts)
    roots: list[Path] = [Path.cwd()]
    configured_media_dir = os.getenv("CORE_MEDIA_DIR")
    if configured_media_dir:
        roots.append(Path(configured_media_dir))
    for root in roots:
        img_root = (root / "img").resolve()
        candidate = (root / rel_path).resolve()
        if candidate.is_relative_to(img_root) and candidate.is_file():
            return candidate, content_type
    return None


def get_location_photo_file(conn, user_id: int) -> tuple[Path, str]:
    loc = repository.get_location(conn, user_id)
    if not loc:
        raise CoreError("photo_not_found", "Фото не найдено", status_code=404)

    photo_media_id = loc.get("photo_media_id")
    if photo_media_id is not None:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT storage_key, content_type
                FROM core_media
                WHERE id = %s AND owner_user_id = %s
                """,
                (photo_media_id, user_id),
            )
            media_row = cur.fetchone()
        if not media_row:
            raise CoreError("photo_not_found", "Фото не найдено", status_code=404)
        media_root = Path(os.getenv("CORE_MEDIA_DIR", "/tmp/toptovar_media")).resolve()
        path = (media_root / media_row["storage_key"]).resolve()
        if not path.is_relative_to(media_root) or not path.is_file():
            raise CoreError("photo_not_found", "Фото не найдено", status_code=404)
        return path, media_row["content_type"]

    resolved = _resolve_safe_img_path(loc.get("photo"))
    if resolved is None:
        raise CoreError("photo_not_found", "Фото не найдено", status_code=404)
    return resolved


def upload_location_photo(
    conn,
    user_id: int,
    raw_bytes: bytes,
    declared_content_type: str | None = None,
) -> MediaUploadResponse:
    stored = media.store_media_bytes(
        conn,
        owner_user_id=user_id,
        raw_bytes=raw_bytes,
        declared_content_type=declared_content_type,
    )
    repository.upsert_location(
        conn,
        user_id,
        photo=str(stored["id"]),
        photo_media_id=stored["id"],
    )
    return MediaUploadResponse(
        id=stored["id"],
        content_type=stored["content_type"],
        size_bytes=stored["size_bytes"],
        sha256=stored["sha256"],
    )


def list_seller_contacts(conn, user_id: int) -> list[ContactResponse]:
    return [ContactResponse(**c) for c in repository.list_contacts(conn, user_id)]


def add_seller_contact(
    conn, user_id: int, payload: ContactCreateRequest, idempotency_key: str = ""
) -> ContactResponse:
    cleaned = validate_contact_value(payload.contacts_type, payload.contacts)
    key = idempotency_key.strip()
    if key:
        row = repository.create_contact_idempotently(
            conn,
            user_id,
            payload.contacts_type,
            cleaned,
            key=key,
            request_hash=hashlib.sha256(payload.model_dump_json().encode()).hexdigest(),
        )
    else:
        row = repository.create_contact(conn, user_id, payload.contacts_type, cleaned)
    return ContactResponse(**row)


def edit_seller_contact(
    conn, actor_user_id: int, contact_id: int, payload: ContactUpdateRequest
) -> ContactResponse:
    existing = repository.get_contact_by_id(conn, contact_id)
    if not existing:
        raise CoreError("not_found", "Contact not found", status_code=404)
    assert_owner(actor_user_id, existing["user_id"])
    cleaned = validate_contact_value(existing["contacts_type"], payload.contacts)
    updated = repository.update_contact(conn, contact_id, cleaned)
    return ContactResponse(**updated)


def remove_seller_contact(conn, actor_user_id: int, contact_id: int) -> None:
    existing = repository.get_contact_by_id(conn, contact_id)
    if not existing:
        raise CoreError("not_found", "Contact not found", status_code=404)
    assert_owner(actor_user_id, existing["user_id"])
    repository.delete_contact(conn, contact_id)


def save_organization(
    conn, user_id: int, payload: OrganizationUpdateRequest
) -> OrganizationResponse:
    cleaned = payload.organization.strip()
    if not cleaned:
        raise CoreError("invalid_organization", "Organization cannot be empty", status_code=422)
    org = repository.update_organization(conn, user_id, cleaned)
    return OrganizationResponse(user_id=user_id, organization=org)
