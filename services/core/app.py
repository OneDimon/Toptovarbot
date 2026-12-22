from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import Depends, FastAPI
from pydantic import BaseModel

from core.auth import require_service_token
from core.auth.api import internal_router as auth_internal_router
from core.auth.api import public_router as auth_public_router
from core.db import DatabasePool
from core.delivery.api import public_router as public_delivery_router, router as delivery_router
from core.errors import register_error_handlers
from core.users.api import internal_router as users_internal_router
from core.users.api import public_router as users_public_router
from core.seller.api import internal_router as seller_internal_router
from core.seller.api import public_router as seller_public_router
from core.catalog.api import router as catalog_public_router
from core.publication.api import internal_router as publication_internal_router
from core.publication.api import public_router as publication_public_router
from core.survey.api import internal_router as survey_internal_router
from core.survey.api import public_router as survey_public_router
from core.payments.api import internal_router as payments_internal_router
from core.payments.api import public_router as wallet_public_router
from core.reviews.api import internal_router as reviews_internal_router
from core.reviews.api import public_router as reviews_public_router
from core.moderation.api import internal_router as moderation_internal_router
from core.moderation.api import public_router as moderation_public_router
from core.verification.api import internal_router as verification_internal_router
from core.verification.api import public_router as verification_public_router
from core.referral.api import admin_router as referral_admin_router
from core.referral.api import internal_router as referral_internal_router
from core.referral.api import public_router as referral_public_router
from core.subscription.api import internal_router as subscription_internal_router
from core.subscription.api import public_router as subscription_public_router
from core.activity_log.api import public_router as activity_log_public_router
from core.notifications.api import internal_router as notifications_internal_router
from core.notifications.api import public_router as notifications_public_router
from core.chat.api import public_router as chat_public_router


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
    app.include_router(public_delivery_router)
    app.include_router(auth_public_router)
    app.include_router(auth_internal_router)
    app.include_router(users_public_router)
    app.include_router(users_internal_router)
    app.include_router(seller_public_router)
    app.include_router(seller_internal_router)
    app.include_router(catalog_public_router)
    app.include_router(publication_public_router)
    app.include_router(publication_internal_router)
    app.include_router(survey_public_router)
    app.include_router(survey_internal_router)
    app.include_router(payments_internal_router)
    app.include_router(wallet_public_router)
    app.include_router(reviews_public_router)
    app.include_router(reviews_internal_router)
    app.include_router(moderation_public_router)
    app.include_router(moderation_internal_router)
    app.include_router(verification_public_router)
    app.include_router(verification_internal_router)
    app.include_router(referral_public_router)
    app.include_router(referral_admin_router)
    app.include_router(referral_internal_router)
    app.include_router(subscription_public_router)
    app.include_router(subscription_internal_router)
    app.include_router(activity_log_public_router)
    app.include_router(notifications_public_router)
    app.include_router(notifications_internal_router)
    app.include_router(chat_public_router)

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
