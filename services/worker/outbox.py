import os
from pathlib import Path
from typing import Any

import httpx


class OutboxWorker:
    def __init__(
        self,
        *,
        core_base_url: str | None = None,
        service_token: str | None = None,
        bot_token: str | None = None,
        channel: str | None = None,
        link_bot: str | None = None,
        timeout: float = 10.0,
    ) -> None:
        self.core_base_url = (
            core_base_url or os.getenv("CORE_BASE_URL", "http://127.0.0.1:8100")
        ).rstrip("/")
        self.service_token = (
            service_token if service_token is not None else os.getenv("CORE_SERVICE_TOKEN", "")
        )
        self.bot_token = bot_token if bot_token is not None else os.getenv("BOT_TOKEN", "")
        self.channel = channel if channel is not None else os.getenv("CHANNEL", "")
        self.link_bot = link_bot if link_bot is not None else os.getenv("LINK_BOT", "")
        self.timeout = timeout

    def _core_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.service_token}",
            "Content-Type": "application/json",
        }

    def claim_events(self, limit: int = 10) -> list[dict[str, Any]]:
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"{self.core_base_url}/internal/v1/outbox/claim",
                headers=self._core_headers(),
                json={"limit": limit},
            )
            resp.raise_for_status()
            return list(resp.json().get("events", []))

    def report_result(
        self,
        event_id: int,
        status: str,
        error: str | None = None,
        retry_delay_seconds: int = 60,
    ) -> dict[str, Any]:
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"{self.core_base_url}/internal/v1/outbox/{event_id}/result",
                headers=self._core_headers(),
                json={
                    "status": status,
                    "error": error,
                    "retry_delay_seconds": retry_delay_seconds,
                },
            )
            resp.raise_for_status()
            return resp.json()

    def deliver_event(self, event: dict[str, Any]) -> tuple[str, str | None]:
        event_type = event.get("event_type")
        if event_type != "product.published":
            return "published", None

        if not self.channel or not self.channel.strip():
            return "failed", "CHANNEL is not configured"
        if not self.bot_token or not self.bot_token.strip():
            return "failed", "BOT_TOKEN is not configured"

        payload = event.get("payload") or {}
        name = payload.get("name", "")
        description = payload.get("description", "")
        price = payload.get("price", 0)
        photo = str(payload.get("photo", "") or "")
        caption = f"{name}\n {description} \n цена:  {price}"

        reply_markup: dict[str, Any] | None = None
        if self.link_bot:
            reply_markup = {
                "inline_keyboard": [[{"text": "🤖 В бота", "url": self.link_bot}]]
            }

        tg_base = f"https://api.telegram.org/bot{self.bot_token}"
        try:
            with httpx.Client(timeout=self.timeout) as client:
                photo_path = Path(photo) if photo else None
                if photo_path and photo_path.is_file():
                    data: dict[str, Any] = {
                        "chat_id": self.channel,
                        "caption": caption,
                    }
                    if reply_markup is not None:
                        import json

                        data["reply_markup"] = json.dumps(reply_markup)
                    with photo_path.open("rb") as f:
                        resp = client.post(
                            f"{tg_base}/sendPhoto",
                            data=data,
                            files={"photo": (photo_path.name, f, "image/jpeg")},
                        )
                elif photo.startswith(("http://", "https://")) or (
                    photo and "/" not in photo and "\\" not in photo
                ):
                    body: dict[str, Any] = {
                        "chat_id": self.channel,
                        "photo": photo,
                        "caption": caption,
                    }
                    if reply_markup is not None:
                        body["reply_markup"] = reply_markup
                    resp = client.post(f"{tg_base}/sendPhoto", json=body)
                else:
                    body = {
                        "chat_id": self.channel,
                        "text": caption,
                    }
                    if reply_markup is not None:
                        body["reply_markup"] = reply_markup
                    resp = client.post(f"{tg_base}/sendMessage", json=body)

                if resp.status_code >= 500:
                    return "pending", f"Telegram server error: HTTP {resp.status_code}"
                if resp.status_code >= 400:
                    try:
                        desc = resp.json().get("description", resp.text)
                    except Exception:
                        desc = resp.text
                    return "failed", f"Telegram API error ({resp.status_code}): {desc}"

                data_json = resp.json()
                if not data_json.get("ok"):
                    return "failed", data_json.get("description", "Telegram API returned ok=false")
                return "published", None
        except httpx.HTTPError as exc:
            return "pending", f"Telegram transport error: {exc}"

    def run_once(self, limit: int = 10) -> int:
        events = self.claim_events(limit=limit)
        for event in events:
            status, error = self.deliver_event(event)
            self.report_result(event["id"], status=status, error=error)
        return len(events)
