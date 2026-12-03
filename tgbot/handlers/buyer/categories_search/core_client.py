import os
import aiohttp


class CoreClient:
    def __init__(self) -> None:
        self.base_url = os.getenv("CORE_BASE_URL", "http://127.0.0.1:8100").rstrip("/")
        self.service_token = os.getenv("CORE_SERVICE_TOKEN", "")

    def _headers(self) -> dict[str, str]:
        headers: dict[str, str] = {}
        if self.service_token:
            headers["Authorization"] = f"Bearer {self.service_token}"
        return headers

    async def search_categories(self, query: str, limit: int = 50) -> list[dict]:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"{self.base_url}/internal/v1/catalog/categories/search",
                params={"q": query, "limit": limit},
                headers=self._headers(),
                timeout=aiohttp.ClientTimeout(total=10),
            ) as resp:
                resp.raise_for_status()
                data = await resp.json()
                return data.get("items", [])

    async def search_sellers(
        self,
        category_one: str,
        category_two: str,
        category_three: str,
        buyer_id: int,
    ) -> dict:
        payload = {
            "category_one": category_one,
            "category_two": category_two,
            "category_three": category_three,
            "buyer_id": buyer_id,
            "save_history": True,
        }
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{self.base_url}/internal/v1/catalog/sellers/search",
                json=payload,
                headers=self._headers(),
                timeout=aiohttp.ClientTimeout(total=10),
            ) as resp:
                resp.raise_for_status()
                return await resp.json()
