import os
from pathlib import Path
from uuid import UUID
from fastapi import APIRouter, Depends, Header, Query, Request, UploadFile
from fastapi.responses import FileResponse
from core.errors import CoreError

from core.auth import require_service_token
from core.auth.security import SessionUser, get_current_session, require_csrf_and_origin
from core.seller.media import MAX_PHOTO_BYTES, store_media_bytes
from core.users.roles import require_ready_role
from core.verification.operations import (
    expire_verification_tasks,
    get_my_verification,
    get_task_by_token,
    list_pending_tasks,
    request_verification,
    submit_verification_result,
    take_verification_task,
)
from core.verification.schemas import (
    SubmitVerificationRequest,
    SubmitVerificationResponse,
    TakeVerificationResponse,
    VerificationRequestResponse,
    VerificationTaskDTO,
)

public_router = APIRouter(prefix="/api/v1/verification", tags=["verification"])
internal_router = APIRouter(
    prefix="/internal/v1/verification",
    tags=["verification"],
    dependencies=[Depends(require_service_token)],
)


@public_router.post(
    "/request",
    response_model=VerificationRequestResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def public_request_verification(
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> VerificationRequestResponse:
    with request.app.state.db_pool.connection() as conn:
        return request_verification(conn, seller_id=session.user_id)


@public_router.get("/my", response_model=VerificationRequestResponse | None)
def public_get_my_verification(
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> VerificationRequestResponse | None:
    with request.app.state.db_pool.connection() as conn:
        return get_my_verification(conn, seller_id=session.user_id)


@public_router.get("/tasks", response_model=list[VerificationTaskDTO])
def public_list_verification_tasks(
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> list[VerificationTaskDTO]:
    with request.app.state.db_pool.connection() as conn:
        return list_pending_tasks(conn, verifier_id=session.user_id)


@public_router.get("/by-token", response_model=VerificationTaskDTO)
def public_get_task_by_token(
    request: Request,
    token: str = Query(min_length=4, max_length=128),
    session: SessionUser = Depends(get_current_session),
) -> VerificationTaskDTO:
    with request.app.state.db_pool.connection() as conn:
        return get_task_by_token(conn, verifier_id=session.user_id, token=token)


@public_router.post(
    "/photos",
    status_code=201,
    dependencies=[Depends(require_csrf_and_origin)],
)
async def public_upload_verification_photo(
    request: Request,
    file: UploadFile,
    session: SessionUser = Depends(get_current_session),
) -> dict[str, str]:
    raw = await file.read(MAX_PHOTO_BYTES + 1)
    with request.app.state.db_pool.connection() as conn:
        require_ready_role(conn, session.user_id, "loader")
        media = store_media_bytes(
            conn,
            owner_user_id=session.user_id,
            raw_bytes=raw,
            declared_content_type=file.content_type,
            namespace="verification",
        )
    return {"photo_url": f"/api/v1/verification/photos/{media['id']}"}


@public_router.get("/photos/{media_id}", response_class=FileResponse)
def public_get_verification_photo(
    media_id: UUID,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> FileResponse:
    with request.app.state.db_pool.connection() as conn:
        media = conn.execute(
            "SELECT storage_key, content_type FROM core_media WHERE id = %s AND starts_with(storage_key, 'verification/')",
            (media_id,),
        ).fetchone()
    if not media:
        raise CoreError("photo_not_found", "Фото не найдено", 404)
    path = Path(os.getenv("CORE_MEDIA_DIR", "/tmp/toptovar_media")) / media["storage_key"]
    if not path.is_file():
        raise CoreError("photo_not_found", "Фото не найдено", 404)
    return FileResponse(path, media_type=media["content_type"], headers={"Cache-Control": "private, no-store"})


@public_router.post(
    "/tasks/{task_id}/take",
    response_model=TakeVerificationResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def public_take_verification_task(
    task_id: int,
    request: Request,
    session: SessionUser = Depends(get_current_session),
    idempotency_key: str = Header(default="", alias="Idempotency-Key"),
) -> TakeVerificationResponse:
    with request.app.state.db_pool.connection() as conn:
        return take_verification_task(
            conn, verifier_id=session.user_id, task_id=task_id, idempotency_key=idempotency_key
        )


@public_router.post(
    "/tasks/{task_id}/submit",
    response_model=SubmitVerificationResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def public_submit_verification(
    task_id: int,
    payload: SubmitVerificationRequest,
    request: Request,
    session: SessionUser = Depends(get_current_session),
    idempotency_key: str = Header(default="", alias="Idempotency-Key"),
) -> SubmitVerificationResponse:
    with request.app.state.db_pool.connection() as conn:
        return submit_verification_result(
            conn,
            verifier_id=session.user_id,
            task_id=task_id,
            payload=payload,
            idempotency_key=idempotency_key,
        )


@internal_router.post("/expire")
def internal_expire_verification(request: Request) -> dict[str, int]:
    with request.app.state.db_pool.connection() as conn:
        return expire_verification_tasks(conn)
