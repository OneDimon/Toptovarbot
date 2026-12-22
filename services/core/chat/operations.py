from psycopg import Connection

from core.chat.repository import (
    COMMUNITY_SUBTITLE,
    COMMUNITY_TITLE,
    ChatRepository,
    _format_location_subtitle,
)
from core.chat.schemas import (
    ChatMessageDTO,
    ChatMessagesResponse,
    ChatRoomDTO,
    ChatRoomListResponse,
    SendChatMessageResponse,
)
from core.errors import CoreError
from core.notifications.repository import insert_notification


def _to_room_dto(row: dict, *, actor_user_id: int) -> ChatRoomDTO:
    room_type = row["room_type"]
    if room_type == "community":
        return ChatRoomDTO(
            id=int(row["id"]),
            room_type="community",
            title=str(row.get("title") or COMMUNITY_TITLE),
            subtitle=str(row.get("subtitle") or COMMUNITY_SUBTITLE),
            buyer_id=None,
            seller_id=None,
            counterparty_user_id=None,
            counterparty_name=None,
            last_message_body=row.get("last_message_body"),
            last_message_at=row.get("last_message_at"),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    buyer_id = int(row["buyer_id"])
    seller_id = int(row["seller_id"])
    seller_org = str(row.get("seller_org") or "").strip()
    seller_name = str(row.get("seller_name") or "").strip()
    buyer_name = str(row.get("buyer_name") or "").strip()

    # Point title & address (never tied to a specific product or price)
    point_title = seller_org or seller_name or str(row.get("title") or f"Точка #{seller_id}")
    point_subtitle = _format_location_subtitle(row) or str(row.get("subtitle") or "")

    if actor_user_id == buyer_id:
        counterparty_id = seller_id
        counterparty_name = seller_org or seller_name or f"Продавец #{seller_id}"
    else:
        counterparty_id = buyer_id
        counterparty_name = buyer_name or f"Покупатель #{buyer_id}"

    return ChatRoomDTO(
        id=int(row["id"]),
        room_type="direct",
        title=point_title,
        subtitle=point_subtitle,
        buyer_id=buyer_id,
        seller_id=seller_id,
        counterparty_user_id=counterparty_id,
        counterparty_name=counterparty_name,
        last_message_body=row.get("last_message_body"),
        last_message_at=row.get("last_message_at"),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _ensure_room_access(room: dict | None, *, actor_user_id: int) -> dict:
    if room is None:
        raise CoreError("chat_not_found", "Чат не найден", 404)
    if room["room_type"] == "direct":
        buyer_id = int(room["buyer_id"])
        seller_id = int(room["seller_id"])
        if actor_user_id not in (buyer_id, seller_id):
            raise CoreError("forbidden", "Доступ к чужому диалогу запрещён", 403)
    return room


def list_chats(
    conn: Connection,
    *,
    user_id: int,
    repo: ChatRepository | None = None,
) -> ChatRoomListResponse:
    repository = repo or ChatRepository()
    community_row = repository.ensure_community_room(conn)
    direct_rows = repository.list_user_direct_rooms(conn, user_id)
    return ChatRoomListResponse(
        community=_to_room_dto(community_row, actor_user_id=user_id),
        direct=[_to_room_dto(r, actor_user_id=user_id) for r in direct_rows],
    )


def open_direct_chat(
    conn: Connection,
    *,
    actor_user_id: int,
    seller_id: int,
    repo: ChatRepository | None = None,
) -> ChatRoomDTO:
    repository = repo or ChatRepository()
    if seller_id == actor_user_id:
        raise CoreError("cannot_chat_with_self", "Нельзя открыть диалог с самим собой", 422)
    with conn.transaction():
        if not repository.user_exists(conn, seller_id):
            raise CoreError("seller_not_found", "Продавец не найден", 404)
        title, subtitle = repository.get_seller_point_title_and_address(conn, seller_id)
        room = repository.get_or_create_direct_room(
            conn,
            buyer_id=actor_user_id,
            seller_id=seller_id,
            title=title,
            subtitle=subtitle,
        )
        full = repository.get_room(conn, int(room["id"])) or room
        return _to_room_dto(full, actor_user_id=actor_user_id)


def get_chat_messages(
    conn: Connection,
    *,
    actor_user_id: int,
    room_id: int,
    before_id: int | None = None,
    limit: int = 50,
    repo: ChatRepository | None = None,
) -> ChatMessagesResponse:
    repository = repo or ChatRepository()
    room = _ensure_room_access(repository.get_room(conn, room_id), actor_user_id=actor_user_id)
    rows = repository.list_messages(conn, room_id, before_id=before_id, limit=limit + 1)
    has_more = len(rows) > limit
    page_rows = rows[-limit:] if has_more else rows
    next_before_id = int(page_rows[0]["id"]) if has_more and page_rows else None
    items = [
        ChatMessageDTO(
            id=int(r["id"]),
            room_id=int(r["room_id"]),
            sender_id=int(r["sender_id"]),
            sender_name=str(r["sender_name"]),
            body=str(r["body"]),
            created_at=r["created_at"],
            is_mine=int(r["sender_id"]) == actor_user_id,
        )
        for r in page_rows
    ]
    return ChatMessagesResponse(
        room=_to_room_dto(room, actor_user_id=actor_user_id),
        items=items,
        next_before_id=next_before_id,
        has_more=has_more,
    )


def send_chat_message(
    conn: Connection,
    *,
    actor_user_id: int,
    room_id: int,
    body: str,
    idempotency_key: str | None = None,
    repo: ChatRepository | None = None,
) -> SendChatMessageResponse:
    repository = repo or ChatRepository()
    cleaned_key = (idempotency_key or "").strip() or None

    with conn.transaction():
        room = _ensure_room_access(repository.get_room(conn, room_id), actor_user_id=actor_user_id)

        if cleaned_key:
            existing = repository.get_message_by_idempotency(
                conn,
                room_id=room_id,
                sender_id=actor_user_id,
                idempotency_key=cleaned_key,
            )
            if existing is not None:
                return SendChatMessageResponse(
                    message=ChatMessageDTO(
                        id=int(existing["id"]),
                        room_id=int(existing["room_id"]),
                        sender_id=int(existing["sender_id"]),
                        sender_name=str(existing["sender_name"]),
                        body=str(existing["body"]),
                        created_at=existing["created_at"],
                        is_mine=True,
                    ),
                    idempotent_replay=True,
                )

        row = repository.insert_message(
            conn,
            room_id=room_id,
            sender_id=actor_user_id,
            body=body,
            idempotency_key=cleaned_key,
        )

        if room["room_type"] == "direct":
            buyer_id = int(room["buyer_id"])
            seller_id = int(room["seller_id"])
            recipient_id = seller_id if actor_user_id == buyer_id else buyer_id
            sender_name = str(row["sender_name"])
            preview = body if len(body) <= 140 else f"{body[:137]}..."
            insert_notification(
                conn,
                user_id=recipient_id,
                category="chat",
                severity="info",
                title=f"Новое сообщение: {sender_name}",
                body=preview,
                action_url=f"/chats/{room_id}",
                action_label="Открыть чат",
                payload={"room_id": room_id, "message_id": int(row["id"]), "sender_id": actor_user_id},
            )
            repository.insert_outbox(
                conn,
                event_type="chat.message_received",
                aggregate_type="chat_message",
                aggregate_id=str(row["id"]),
                payload={
                    "room_id": room_id,
                    "message_id": int(row["id"]),
                    "recipient_id": recipient_id,
                    "sender_id": actor_user_id,
                    "sender_name": sender_name,
                    "body_preview": preview,
                },
            )

        return SendChatMessageResponse(
            message=ChatMessageDTO(
                id=int(row["id"]),
                room_id=int(row["room_id"]),
                sender_id=int(row["sender_id"]),
                sender_name=str(row["sender_name"]),
                body=str(row["body"]),
                created_at=row["created_at"],
                is_mine=True,
            ),
            idempotent_replay=False,
        )
