import os
from typing import Any

import httpx


class CoreClient:
    def __init__(
        self,
        base_url: str | None = None,
        service_token: str | None = None,
        timeout: float = 10.0,
    ) -> None:
        self.base_url = (base_url or os.getenv("CORE_BASE_URL", "http://127.0.0.1:8100")).rstrip("/")
        self.service_token = service_token or os.getenv("CORE_SERVICE_TOKEN", "")
        self.timeout = timeout

    def _headers(self, acting_user_id: int) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.service_token}",
            "X-TT-Acting-User": str(acting_user_id),
            "Content-Type": "application/json",
        }

    async def confirm_bot_login(self, acting_user_id: int, code: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(
                f"{self.base_url}/internal/v1/auth/bot-login/confirm",
                headers=self._headers(acting_user_id),
                json={"code": code},
            )
            resp.raise_for_status()
            return resp.json()

    async def sync_contact(
        self,
        acting_user_id: int,
        phone: str,
        name: str | None = None,
        sponsor_code: str | None = None,
        offerta: bool | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"phone": phone}
        if name is not None:
            payload["name"] = name
        if sponsor_code is not None:
            payload["sponsor_code"] = sponsor_code
        if offerta is not None:
            payload["offerta"] = offerta
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(
                f"{self.base_url}/internal/v1/users/sync-contact",
                headers=self._headers(acting_user_id),
                json=payload,
            )
            resp.raise_for_status()
            return resp.json()

    async def create_delivery(
        self, buyer_id: int, payload: dict[str, str], key: str
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/internal/v1/delivery/orders",
                headers={**self._headers(buyer_id), "Idempotency-Key": key},
                json=payload,
            )
            response.raise_for_status()
            return response.json()

    async def list_deliveries(self, buyer_id: int) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(
                f"{self.base_url}/internal/v1/delivery/orders",
                headers=self._headers(buyer_id),
            )
            response.raise_for_status()
            return response.json()
