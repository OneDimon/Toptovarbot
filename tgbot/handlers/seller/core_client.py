import os
from typing import Any

import httpx


class CoreClient:
    def __init__(
        self,
        base_url: str | None = None,
        service_token: str | None = None,
    ) -> None:
        self.base_url = (base_url or os.getenv("CORE_API_URL") or os.getenv("CORE_URL", "http://127.0.0.1:8100")).rstrip("/")
        self.service_token = service_token or os.getenv("CORE_SERVICE_TOKEN", "")

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.service_token}"} if self.service_token else {}

    async def get_profile(self, user_id: int) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{self.base_url}/internal/v1/seller/{user_id}/profile",
                headers=self._headers(),
            )
            resp.raise_for_status()
            return resp.json()

    async def save_location(self, user_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.put(
                f"{self.base_url}/internal/v1/seller/{user_id}/location",
                json=payload,
                headers=self._headers(),
            )
            resp.raise_for_status()
            return resp.json()

    async def upload_location_photo(
        self, user_id: int, filename: str, content: bytes, content_type: str = "image/jpeg"
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{self.base_url}/internal/v1/seller/{user_id}/location/photo",
                files={"file": (filename, content, content_type)},
                headers=self._headers(),
            )
            resp.raise_for_status()
            return resp.json()

    async def list_contacts(self, user_id: int) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{self.base_url}/internal/v1/seller/{user_id}/contacts",
                headers=self._headers(),
            )
            resp.raise_for_status()
            return resp.json()

    async def add_contact(self, user_id: int, contacts_type: str, contacts: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{self.base_url}/internal/v1/seller/{user_id}/contacts",
                json={"contacts_type": contacts_type, "contacts": contacts},
                headers=self._headers(),
            )
            resp.raise_for_status()
            return resp.json()

    async def edit_contact(self, user_id: int, contact_id: int, contacts: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.patch(
                f"{self.base_url}/internal/v1/seller/{user_id}/contacts/{contact_id}",
                json={"contacts": contacts},
                headers=self._headers(),
            )
            resp.raise_for_status()
            return resp.json()

    async def delete_contact(self, user_id: int, contact_id: int) -> None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.delete(
                f"{self.base_url}/internal/v1/seller/{user_id}/contacts/{contact_id}",
                headers=self._headers(),
            )
            resp.raise_for_status()

    async def update_organization(self, user_id: int, organization: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.put(
                f"{self.base_url}/internal/v1/seller/{user_id}/organization",
                json={"organization": organization},
                headers=self._headers(),
            )
            resp.raise_for_status()
            return resp.json()
