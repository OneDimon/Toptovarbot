import hmac
import os
from fastapi import Header

from core.errors import CoreError


def require_service_token(
    authorization: str | None = Header(default=None),
) -> None:
    expected = os.getenv("CORE_SERVICE_TOKEN", "")
    if not expected:
        raise CoreError(
            code="service_token_unconfigured",
            message="CORE_SERVICE_TOKEN is not configured",
            status_code=503,
        )
    if not authorization or not authorization.startswith("Bearer "):
        raise CoreError(
            code="unauthorized",
            message="Missing or invalid Authorization header",
            status_code=401,
        )
    provided = authorization.removeprefix("Bearer ").strip()
    if not hmac.compare_digest(provided, expected):
        raise CoreError(
            code="forbidden",
            message="Invalid service token",
            status_code=403,
        )
