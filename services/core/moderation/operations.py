import hashlib
import json

from psycopg import Connection

from core.errors import CoreError
from core.moderation.schemas import (
    AdminAuditDTO,
    CreateLocationCheckRequest,
    GrantAdminResponse,
    LocationCheckDTO,
    LocationCheckResponse,
    SellerSearchItemDTO,
)
from core.users.roles import require_ready_role


def require_admin(conn: Connection, user_id: int) -> None:
    row = conn.execute("SELECT rights FROM users WHERE user_id = %s", (user_id,)).fetchone()
    if not row or row["rights"] != "admin":
        raise CoreError("forbidden", "Требуются права администратора", 403)


def search_seller_for_check(conn: Connection, query: str) -> list[SellerSearchItemDTO]:
    q = query.strip()
    if not q:
        return []
    like_q = f"%{q}%"
    rows = conn.execute(
        """
        SELECT DISTINCT ON (u.user_id)
            u.user_id AS seller_id,
            u.name,
            u.organization,
            l.address,
            l.name_of_place,
            l.photo AS seller_photo
        FROM users u
        LEFT JOIN contacts c ON c.user_id = u.user_id
        LEFT JOIN location l ON l.user_id = u.user_id
        WHERE u.name ILIKE %s OR c.contacts ILIKE %s OR u.organization ILIKE %s
        ORDER BY u.user_id DESC
        LIMIT 10
        """,
        (like_q, like_q, like_q),
    ).fetchall()
    return [SellerSearchItemDTO.model_validate(r) for r in rows]


def _get_check_row(conn: Connection, check_id: int) -> dict | None:
    return conn.execute(
        """
        SELECT
            cls.id, cls.seller_id, s.name AS seller_name,
            cls.loader_id, ld.name AS loader_name,
            cls.confirmind_id, cls.text_address, cls.comment_loader,
            cls.photo, l.photo AS seller_photo,
            cls.checked, cls.confirmed, cls.comment_admin, cls.date_confirmed
        FROM confirm_location_seller cls
        LEFT JOIN users s ON s.user_id = cls.seller_id
        LEFT JOIN users ld ON ld.user_id = cls.loader_id
        LEFT JOIN location l ON l.user_id = cls.seller_id
        WHERE cls.id = %s
        """,
        (check_id,),
    ).fetchone()


def create_location_check(
    conn: Connection,
    *,
    loader_id: int,
    payload: CreateLocationCheckRequest,
    idempotency_key: str,
) -> LocationCheckResponse:
    if not idempotency_key or not idempotency_key.strip():
        raise CoreError("missing_idempotency_key", "Idempotency-Key header is required", 400)

    scoped_key = hashlib.sha256(f"mod.check:{loader_id}:{idempotency_key}".encode("utf-8")).hexdigest()
    request_hash = hashlib.sha256(payload.model_dump_json().encode("utf-8")).hexdigest()
    lock = int.from_bytes(bytes.fromhex(scoped_key[:16]), "big", signed=True)

    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s::bigint)", (lock,))
        require_ready_role(conn, loader_id, "loader")

        existing = conn.execute(
            "SELECT request_hash, response_body FROM core_idempotency WHERE idempotency_key = %s FOR UPDATE",
            (scoped_key,),
        ).fetchone()
        if existing is not None:
            if existing["request_hash"] != request_hash:
                raise CoreError("idempotency_conflict", "Idempotency-Key already used with different payload", 409)
            cached = dict(existing["response_body"])
            cached["idempotent_replay"] = True
            return LocationCheckResponse.model_validate(cached)

        seller = conn.execute("SELECT user_id FROM users WHERE user_id = %s", (payload.seller_id,)).fetchone()
        if seller is None:
            raise CoreError("seller_not_found", "Продавец не найден", 404)

        row = conn.execute(
            """
            INSERT INTO confirm_location_seller (
                seller_id, loader_id, text_address, comment_loader, photo, checked, confirmed
            )
            VALUES (%s, %s, %s, %s, %s, FALSE, FALSE)
            RETURNING id
            """,
            (payload.seller_id, loader_id, payload.text_address, payload.comment_loader or None, payload.photo),
        ).fetchone()
        full = _get_check_row(conn, int(row["id"]))
        response = LocationCheckResponse(check=LocationCheckDTO.model_validate(full), idempotent_replay=False)
        conn.execute(
            """
            INSERT INTO core_idempotency (idempotency_key, operation, request_hash, status_code, response_body)
            VALUES (%s, 'create_location_check', %s, 201, %s::jsonb)
            """,
            (scoped_key, request_hash, json.dumps(response.model_dump(mode="json"), default=str)),
        )
        return response


def list_location_checks(conn: Connection, *, admin_id: int, status_filter: str = "pending") -> list[LocationCheckDTO]:
    require_admin(conn, admin_id)
    where = "WHERE cls.checked = FALSE" if status_filter == "pending" else ""
    rows = conn.execute(
        f"""
        SELECT
            cls.id, cls.seller_id, s.name AS seller_name,
            cls.loader_id, ld.name AS loader_name,
            cls.confirmind_id, cls.text_address, cls.comment_loader,
            cls.photo, l.photo AS seller_photo,
            cls.checked, cls.confirmed, cls.comment_admin, cls.date_confirmed
        FROM confirm_location_seller cls
        LEFT JOIN users s ON s.user_id = cls.seller_id
        LEFT JOIN users ld ON ld.user_id = cls.loader_id
        LEFT JOIN location l ON l.user_id = cls.seller_id
        {where}
        ORDER BY cls.id DESC
        LIMIT 100
        """
    ).fetchall()
    return [LocationCheckDTO.model_validate(r) for r in rows]


def decide_location_check(
    conn: Connection,
    *,
    admin_id: int,
    check_id: int,
    approved: bool,
    comment_admin: str | None,
    idempotency_key: str,
) -> LocationCheckResponse:
    if not idempotency_key or not idempotency_key.strip():
        raise CoreError("missing_idempotency_key", "Idempotency-Key header is required", 400)

    scoped_key = hashlib.sha256(f"mod.decide:{admin_id}:{check_id}:{idempotency_key}".encode("utf-8")).hexdigest()
    request_hash = hashlib.sha256(
        json.dumps({"approved": approved, "comment_admin": comment_admin}, sort_keys=True).encode("utf-8")
    ).hexdigest()
    lock = int.from_bytes(bytes.fromhex(scoped_key[:16]), "big", signed=True)

    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s::bigint)", (lock,))
        require_admin(conn, admin_id)

        existing = conn.execute(
            "SELECT request_hash, response_body FROM core_idempotency WHERE idempotency_key = %s FOR UPDATE",
            (scoped_key,),
        ).fetchone()
        if existing is not None:
            if existing["request_hash"] != request_hash:
                raise CoreError("idempotency_conflict", "Idempotency-Key already used with different payload", 409)
            cached = dict(existing["response_body"])
            cached["idempotent_replay"] = True
            return LocationCheckResponse.model_validate(cached)

        updated = conn.execute(
            """
            UPDATE confirm_location_seller
            SET checked = TRUE,
                confirmed = %s,
                confirmind_id = %s,
                comment_admin = %s,
                date_confirmed = CURRENT_TIMESTAMP
            WHERE id = %s AND checked = FALSE
            RETURNING id, seller_id
            """,
            (approved, admin_id, comment_admin or None, check_id),
        ).fetchone()
        if updated is None:
            exists = conn.execute("SELECT id FROM confirm_location_seller WHERE id = %s", (check_id,)).fetchone()
            if exists is None:
                raise CoreError("check_not_found", "Заявка на проверку не найдена", 404)
            raise CoreError("already_moderated", "Решение по этой проверке уже принято", 409)

        if approved:
            conn.execute(
                "UPDATE location SET checked = TRUE, checked_at = CURRENT_TIMESTAMP WHERE user_id = %s",
                (updated["seller_id"],),
            )

        action = "approve_location" if approved else "reject_location"
        conn.execute(
            """
            INSERT INTO core_admin_audit (actor_user_id, action, target_user_id, details)
            VALUES (%s, %s, %s, %s::jsonb)
            """,
            (admin_id, action, updated["seller_id"], json.dumps({"check_id": check_id, "comment_admin": comment_admin})),
        )
        conn.execute(
            """
            INSERT INTO core_outbox (event_type, aggregate_type, aggregate_id, payload)
            VALUES ('location_check.decided', 'confirm_location_seller', %s, %s::jsonb)
            """,
            (
                str(check_id),
                json.dumps(
                    {"check_id": check_id, "seller_id": updated["seller_id"], "approved": approved},
                    default=str,
                ),
            ),
        )
        full = _get_check_row(conn, check_id)
        response = LocationCheckResponse(check=LocationCheckDTO.model_validate(full), idempotent_replay=False)
        conn.execute(
            """
            INSERT INTO core_idempotency (idempotency_key, operation, request_hash, status_code, response_body)
            VALUES (%s, 'decide_location_check', %s, 200, %s::jsonb)
            """,
            (scoped_key, request_hash, json.dumps(response.model_dump(mode="json"), default=str)),
        )
        return response


def grant_admin_rights(conn: Connection, *, admin_id: int, target_user_id: int) -> GrantAdminResponse:
    with conn.transaction():
        require_admin(conn, admin_id)
        target = conn.execute("SELECT user_id, rights FROM users WHERE user_id = %s", (target_user_id,)).fetchone()
        if target is None:
            raise CoreError("user_not_found", "Пользователь с таким ID не найден", 404)
        if target["rights"] == "admin":
            return GrantAdminResponse(target_user_id=target_user_id, rights="admin", already_admin=True)

        conn.execute("UPDATE users SET rights = 'admin' WHERE user_id = %s", (target_user_id,))
        conn.execute(
            """
            INSERT INTO core_admin_audit (actor_user_id, action, target_user_id, details)
            VALUES (%s, 'grant_admin', %s, '{}'::jsonb)
            """,
            (admin_id, target_user_id),
        )
        return GrantAdminResponse(target_user_id=target_user_id, rights="admin", already_admin=False)


def list_admin_audit(conn: Connection, *, admin_id: int, limit: int = 50) -> list[AdminAuditDTO]:
    require_admin(conn, admin_id)
    rows = conn.execute(
        """
        SELECT id, actor_user_id, action, target_user_id, details, created_at
        FROM core_admin_audit
        ORDER BY id DESC
        LIMIT %s
        """,
        (limit,),
    ).fetchall()
    return [AdminAuditDTO.model_validate(r) for r in rows]
