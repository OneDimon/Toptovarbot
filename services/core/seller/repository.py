from typing import Any
from uuid import UUID

from psycopg.types.json import Jsonb

from core.errors import CoreError


def get_organization(conn, user_id: int) -> str | None:
    with conn.cursor() as cur:
        cur.execute("SELECT organization FROM users WHERE user_id = %s", (user_id,))
        row = cur.fetchone()
    if not row:
        return None
    return row["organization"] if isinstance(row, dict) else row[0]


def update_organization(conn, user_id: int, organization: str) -> str | None:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE users SET organization = %s WHERE user_id = %s RETURNING organization",
            (organization, user_id),
        )
        row = cur.fetchone()
    if not row:
        return None
    return row["organization"] if isinstance(row, dict) else row[0]


def get_location(conn, user_id: int) -> dict[str, Any] | None:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, user_id, name_of_place, sector, building, floar, line, place, address, photo, photo_media_id
            FROM location
            WHERE user_id = %s
            ORDER BY id DESC
            LIMIT 1
            """,
            (user_id,),
        )
        row = cur.fetchone()
    return dict(row) if row else None


def upsert_location(
    conn,
    user_id: int,
    *,
    name_of_place: str | None = None,
    sector: str | None = None,
    building: str | None = None,
    floar: str | None = None,
    line: str | None = None,
    place: str | None = None,
    address: str | None = None,
    photo: str | None = None,
    photo_media_id: UUID | None = None,
) -> dict[str, Any]:
    existing = get_location(conn, user_id)
    if existing:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE location
                SET name_of_place = COALESCE(%s, name_of_place),
                    sector = COALESCE(%s, sector),
                    building = COALESCE(%s, building),
                    floar = COALESCE(%s, floar),
                    line = COALESCE(%s, line),
                    place = COALESCE(%s, place),
                    address = COALESCE(%s, address),
                    photo = COALESCE(%s, photo),
                    photo_media_id = COALESCE(%s, photo_media_id),
                    updated_at = NOW()
                WHERE id = %s
                RETURNING id, user_id, name_of_place, sector, building, floar, line, place, address, photo, photo_media_id
                """,
                (
                    name_of_place,
                    sector,
                    building,
                    floar,
                    line,
                    place,
                    address,
                    photo,
                    photo_media_id,
                    existing["id"],
                ),
            )
            row = cur.fetchone()
        return dict(row)

    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO location (
                user_id, name_of_place, sector, building, floar, line, place, address, photo, photo_media_id
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id, user_id, name_of_place, sector, building, floar, line, place, address, photo, photo_media_id
            """,
            (
                user_id,
                name_of_place,
                sector,
                building,
                floar,
                line,
                place,
                address,
                photo,
                photo_media_id,
            ),
        )
        row = cur.fetchone()
    return dict(row)


def list_contacts(conn, user_id: int) -> list[dict[str, Any]]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, user_id, contacts_type, contacts
            FROM contacts
            WHERE user_id = %s
            ORDER BY id ASC
            """,
            (user_id,),
        )
        rows = cur.fetchall()
    return [dict(r) for r in rows]


def get_contact_by_id(conn, contact_id: int) -> dict[str, Any] | None:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id, user_id, contacts_type, contacts FROM contacts WHERE id = %s",
            (contact_id,),
        )
        row = cur.fetchone()
    return dict(row) if row else None


def create_contact(
    conn, user_id: int, contacts_type: str, contacts: str
) -> dict[str, Any]:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO contacts (user_id, contacts_type, contacts)
            VALUES (%s, %s, %s)
            RETURNING id, user_id, contacts_type, contacts
            """,
            (user_id, contacts_type, contacts),
        )
        row = cur.fetchone()
    return dict(row)


def create_contact_idempotently(
    conn,
    user_id: int,
    contacts_type: str,
    contacts: str,
    *,
    key: str,
    request_hash: str,
) -> dict[str, Any]:
    with conn.transaction(), conn.cursor() as cur:
        # A concurrent insert for this key waits until the first transaction finishes.
        cur.execute(
            """
            INSERT INTO core_seller_contact_idempotency (
                user_id, idempotency_key, request_hash, response_body
            )
            VALUES (%s, %s, %s, '{}'::jsonb)
            ON CONFLICT (user_id, idempotency_key) DO NOTHING
            RETURNING idempotency_key
            """,
            (user_id, key, request_hash),
        )
        if cur.fetchone() is not None:
            row = create_contact(conn, user_id, contacts_type, contacts)
            cur.execute(
                """
                UPDATE core_seller_contact_idempotency SET response_body = %s
                WHERE user_id = %s AND idempotency_key = %s
                """,
                (Jsonb(row), user_id, key),
            )
            return row

        cur.execute(
            """
            SELECT request_hash, response_body FROM core_seller_contact_idempotency
            WHERE user_id = %s AND idempotency_key = %s
            """,
            (user_id, key),
        )
        existing = cur.fetchone()
        if existing is None or existing["request_hash"] != request_hash:
            raise CoreError(
                "idempotency_conflict",
                "Idempotency-Key already used with different payload",
                status_code=409,
            )
        return existing["response_body"]


def update_contact(conn, contact_id: int, contacts: str) -> dict[str, Any] | None:
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE contacts
            SET contacts = %s, updated_at = NOW()
            WHERE id = %s
            RETURNING id, user_id, contacts_type, contacts
            """,
            (contacts, contact_id),
        )
        row = cur.fetchone()
    return dict(row) if row else None


def delete_contact(conn, contact_id: int) -> None:
    with conn.cursor() as cur:
        cur.execute("DELETE FROM contacts WHERE id = %s", (contact_id,))
