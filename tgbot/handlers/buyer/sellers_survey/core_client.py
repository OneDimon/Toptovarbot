import os
from typing import Any

import aiohttp


class SurveyCoreClient:
    """Thin async client for Core survey internal endpoints."""

    def __init__(
        self,
        base_url: str | None = None,
        service_token: str | None = None,
    ) -> None:
        self.base_url = (base_url or os.getenv("CORE_API_URL", "http://127.0.0.1:8100")).rstrip("/")
        self.service_token = service_token or os.getenv("CORE_SERVICE_TOKEN", "")

    @property
    def enabled(self) -> bool:
        return bool(self.service_token)

    def _headers(self) -> dict[str, str]:
        return {
            "X-Service-Token": self.service_token,
            "Content-Type": "application/json",
        }

    async def create_survey(
        self,
        *,
        buyer_id: int,
        product_name: str,
        category_id: int | None = None,
        category_name: str | None = None,
        photo_url: str | None = None,
        seller_ids: list[int] | None = None,
    ) -> dict[str, Any] | None:
        if not self.enabled:
            return None
        payload = {
            "buyer_id": buyer_id,
            "category_id": category_id,
            "category_name": category_name,
            "product_name": product_name,
            "photo_url": photo_url,
            "status": "active",
            "seller_ids": seller_ids or [],
        }
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{self.base_url}/internal/v1/surveys",
                json=payload,
                headers=self._headers(),
                timeout=aiohttp.ClientTimeout(total=10),
            ) as resp:
                if resp.status >= 400:
                    return None
                return await resp.json()

    async def respond_assignment(
        self,
        *,
        assignment_id: int,
        seller_id: int,
        response_type: str,
        price: float | None = None,
        quantity: int | None = None,
        photo_url: str | None = None,
        analogs: list[dict[str, Any]] | None = None,
        wait_days: int | None = None,
    ) -> dict[str, Any] | None:
        if not self.enabled:
            return None
        payload: dict[str, Any] = {
            "seller_id": seller_id,
            "response_type": response_type,
        }
        if price is not None:
            payload["price"] = price
        if quantity is not None:
            payload["quantity"] = quantity
        if photo_url is not None:
            payload["photo_url"] = photo_url
        if analogs is not None:
            payload["analogs"] = analogs
        if wait_days is not None:
            payload["wait_days"] = wait_days
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{self.base_url}/internal/v1/surveys/assignments/{assignment_id}/respond",
                json=payload,
                headers=self._headers(),
                timeout=aiohttp.ClientTimeout(total=10),
            ) as resp:
                if resp.status >= 400:
                    return None
                return await resp.json()
