from fastapi import APIRouter, Depends, Header, Query, Request, Response

from core.auth.security import SessionUser, get_current_session, require_csrf_and_origin
from core.chat.operations import (
    get_chat_messages,
    list_chats,
    open_direct_chat,
    send_chat_message,
)
from core.chat.schemas import (
    ChatMessagesResponse,
    ChatRoomDTO,
    ChatRoomListResponse,
    OpenDirectChatRequest,
    SendChatMessageRequest,
    SendChatMessageResponse,
)

public_router = APIRouter(prefix="/api/v1/chats", tags=["chat"])


@public_router.get("", response_model=ChatRoomListResponse)
def public_list_chats(
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> ChatRoomListResponse:
    with request.app.state.db_pool.connection() as conn:
        return list_chats(conn, user_id=session.user_id)


@public_router.post(
    "/direct",
    response_model=ChatRoomDTO,
    dependencies=[Depends(require_csrf_and_origin)],
)
def public_open_direct_chat(
    payload: OpenDirectChatRequest,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> ChatRoomDTO:
    with request.app.state.db_pool.connection() as conn:
        return open_direct_chat(
            conn,
            actor_user_id=session.user_id,
            seller_id=payload.seller_id,
        )


@public_router.get("/{room_id}/messages", response_model=ChatMessagesResponse)
def public_get_chat_messages(
    room_id: int,
    request: Request,
    before_id: int | None = Query(default=None, ge=1),
    limit: int = Query(default=50, ge=1, le=100),
    session: SessionUser = Depends(get_current_session),
) -> ChatMessagesResponse:
    with request.app.state.db_pool.connection() as conn:
        return get_chat_messages(
            conn,
            actor_user_id=session.user_id,
            room_id=room_id,
            before_id=before_id,
            limit=limit,
        )


@public_router.post(
    "/{room_id}/messages",
    response_model=SendChatMessageResponse,
    status_code=201,
    dependencies=[Depends(require_csrf_and_origin)],
)
def public_send_chat_message(
    room_id: int,
    payload: SendChatMessageRequest,
    request: Request,
    response: Response,
    session: SessionUser = Depends(get_current_session),
    idempotency_key: str = Header(default="", alias="Idempotency-Key"),
) -> SendChatMessageResponse:
    with request.app.state.db_pool.connection() as conn:
        result = send_chat_message(
            conn,
            actor_user_id=session.user_id,
            room_id=room_id,
            body=payload.body,
            idempotency_key=idempotency_key or None,
        )
    if result.idempotent_replay:
        response.status_code = 200
    return result
