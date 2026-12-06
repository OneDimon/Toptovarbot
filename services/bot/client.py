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

    async def list_loader_open_deliveries(
        self, loader_id: int, only_matching: bool = False
    ) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(
                f"{self.base_url}/internal/v1/delivery/loader/open",
                params={"only_matching": str(only_matching).lower()},
                headers=self._headers(loader_id),
            )
            response.raise_for_status()
            return response.json()

    async def list_loader_deliveries(self, loader_id: int) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(
                f"{self.base_url}/internal/v1/delivery/loader/mine",
                headers=self._headers(loader_id),
            )
            response.raise_for_status()
            return response.json()

    async def take_delivery(self, loader_id: int, order_id: int, key: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/internal/v1/delivery/take",
                headers={**self._headers(loader_id), "Idempotency-Key": key},
                json={"order_id": order_id, "loader_id": loader_id},
            )
            response.raise_for_status()
            return response.json()

    async def start_delivery(self, loader_id: int, order_id: int, key: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/internal/v1/delivery/{order_id}/start",
                headers={**self._headers(loader_id), "Idempotency-Key": key},
            )
            response.raise_for_status()
            return response.json()

    async def complete_delivery(
        self,
        loader_id: int,
        order_id: int,
        photo_done: str,
        comment_done: str | None,
        key: str,
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/internal/v1/delivery/{order_id}/complete",
                headers={**self._headers(loader_id), "Idempotency-Key": key},
                json={"photo_done": photo_done, "comment_done": comment_done},
            )
            response.raise_for_status()
            return response.json()

    async def create_review(
        self,
        author_id: int,
        interaction_type: str,
        interaction_ref: int,
        rating: int,
        review_text: str | None,
        key: str,
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/internal/v1/reviews",
                headers={**self._headers(author_id), "Idempotency-Key": key},
                json={
                    "interaction_type": interaction_type,
                    "interaction_ref": interaction_ref,
                    "rating": rating,
                    "review_text": review_text,
                },
            )
            response.raise_for_status()
            return response.json()

    async def get_public_profile(self, acting_user_id: int, target_user_id: int) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(
                f"{self.base_url}/internal/v1/users/{target_user_id}/profile",
                headers=self._headers(acting_user_id),
            )
            response.raise_for_status()
            return response.json()

    async def list_user_reviews(
        self,
        acting_user_id: int,
        target_user_id: int,
        role: str = "all",
        page: int = 1,
        limit: int = 10,
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(
                f"{self.base_url}/internal/v1/users/{target_user_id}/reviews",
                params={"role": role, "page": page, "limit": limit},
                headers=self._headers(acting_user_id),
            )
            response.raise_for_status()
            return response.json()

    async def grant_admin_rights(self, actor_id: int, target_user_id: int) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/internal/v1/admin/rights/grant",
                headers=self._headers(actor_id),
                json={"target_user_id": target_user_id},
            )
            response.raise_for_status()
            return response.json()

    async def decide_location_check(
        self,
        actor_id: int,
        check_id: int,
        approved: bool,
        comment_admin: str | None,
        key: str,
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/internal/v1/admin/location-checks/{check_id}/decision",
                headers={**self._headers(actor_id), "Idempotency-Key": key},
                json={"approved": approved, "comment_admin": comment_admin},
            )
            response.raise_for_status()
            return response.json()
