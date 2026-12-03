from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import Depends, FastAPI
from pydantic import BaseModel

from core.auth import require_service_token
from core.db import DatabasePool
from core.delivery.api import router as delivery_router
from core.errors import register_error_handlers


class HealthResponse(BaseModel):
    status: str
    service: str = "toptovar-core"


def create_app(db_pool: DatabasePool | None = None) -> FastAPI:
    pool = db_pool or DatabasePool()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.db_pool = pool
        pool.open()
        try:
            yield
        finally:
            pool.close()

    app = FastAPI(
        title="Toptovar Core API",
        version="0.1.0",
        lifespan=lifespan,
    )
    register_error_handlers(app)
    app.include_router(delivery_router)

    @app.get("/api/v1/health", response_model=HealthResponse, tags=["health"])
    def public_health() -> HealthResponse:
        return HealthResponse(status="ok")

    @app.get(
        "/internal/v1/health",
        response_model=HealthResponse,
        tags=["health"],
        dependencies=[Depends(require_service_token)],
    )
    def internal_health() -> HealthResponse:
        return HealthResponse(status="ok")

    return app


app = create_app()
