import logging
import os
import re
from pathlib import Path
from typing import Any

import httpx

logger = logging.getLogger(__name__)
_BOT_TOKEN_RE = re.compile(r"bot\d+:[A-Za-z0-9_-]+")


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

    def _sanitize_error(self, text: str) -> str:
        sanitized = _BOT_TOKEN_RE.sub("bot***", text)
        if self.bot_token:
            sanitized = sanitized.replace(self.bot_token, "***")
        return sanitized

    def deliver_event(self, event: dict[str, Any]) -> tuple[str, str | None]:
        event_type = event.get("event_type")
        if event_type == "delivery.taken":
            return self._deliver_delivery_taken(event)
        if event_type == "delivery.started":
            return self._deliver_delivery_started(event)
        if event_type == "delivery.completed":
            return self._deliver_delivery_completed(event)
        if event_type == "subscription.purchased":
            return self._deliver_subscription_purchased(event)
        if event_type == "withdrawal.requested":
            return self._deliver_withdrawal_requested(event)
        if event_type == "location_check.decided":
            return self._deliver_location_check_decided(event)
        if event_type in ("referral.inactivity_alert", "referral.upline_alert"):
            return self._deliver_referral_alert(event, event_type)
        if event_type == "survey.seller_assigned":
            return self._deliver_survey_seller_assigned(event)
        if event_type == "survey.queued":
            return self._deliver_survey_queued(event)
        if event_type == "chat.message_received":
            return self._deliver_chat_message_received(event)
        if event_type != "product.published":
            return "unhandled", f"Unhandled event_type: {event_type}"

        if not self.channel or not self.channel.strip():
            return "failed", "CHANNEL is not configured"
        if not self.bot_token or not self.bot_token.strip():
            return "failed", "BOT_TOKEN is not configured"

        payload = event.get("payload") or {}
        name = payload.get("name", "")
        description = payload.get("description", "")
        price = payload.get("price", 0)
        quantity = payload.get("quantity")
        date_publication = payload.get("date_publication")
        photo = str(payload.get("photo", "") or "")
        caption_parts = [f"{name}\n {description} \n цена:  {price}"]
        if quantity is not None:
            caption_parts.append(f"Количество: ~{quantity} шт. (уточняйте у продавца)")
        if date_publication:
            caption_parts.append(f"Дата: {date_publication}")
        caption = "\n".join(caption_parts)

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
                elif photo.startswith("/api/v1/products/photos/") and payload.get("product_id"):
                    import json

                    product_id = payload.get("product_id")
                    photo_resp = client.get(
                        f"{self.core_base_url}/api/v1/products/{product_id}/photo"
                    )
                    if photo_resp.status_code >= 500:
                        return "pending", self._sanitize_error(
                            f"Product photo fetch server error: HTTP {photo_resp.status_code}"
                        )
                    if photo_resp.status_code >= 400 or not photo_resp.content:
                        return "failed", self._sanitize_error(
                            f"Product photo fetch failed (HTTP {photo_resp.status_code})"
                        )
                    content_type = (
                        photo_resp.headers.get("content-type", "image/jpeg")
                        .split(";", 1)[0]
                        .strip()
                        .lower()
                    )
                    if content_type == "image/png":
                        filename = "product.png"
                    elif content_type == "image/webp":
                        filename = "product.webp"
                    else:
                        filename = "product.jpg"
                        if not content_type.startswith("image/"):
                            content_type = "image/jpeg"
                    data = {
                        "chat_id": self.channel,
                        "caption": caption,
                    }
                    if reply_markup is not None:
                        data["reply_markup"] = json.dumps(reply_markup)
                    resp = client.post(
                        f"{tg_base}/sendPhoto",
                        data=data,
                        files={"photo": (filename, photo_resp.content, content_type)},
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
                    return "pending", self._sanitize_error(f"Telegram server error: HTTP {resp.status_code}")
                if resp.status_code >= 400:
                    try:
                        desc = resp.json().get("description", resp.text)
                    except Exception:
                        desc = resp.text
                    return "failed", self._sanitize_error(f"Telegram API error ({resp.status_code}): {desc}")

                data_json = resp.json()
                if not data_json.get("ok"):
                    return "failed", self._sanitize_error(
                        data_json.get("description", "Telegram API returned ok=false")
                    )
                return "published", None
        except httpx.HTTPError as exc:
            return "pending", self._sanitize_error(f"Telegram transport error: {exc}")

    def _send_tg_message_with_markup(
        self,
        chat_id: int | str,
        text: str,
        reply_markup: dict[str, Any] | None = None,
    ) -> tuple[str, str | None]:
        if not self.bot_token or not self.bot_token.strip():
            return "failed", "BOT_TOKEN is not configured"
        tg_base = f"https://api.telegram.org/bot{self.bot_token}"
        body: dict[str, Any] = {"chat_id": chat_id, "text": text}
        if reply_markup is not None:
            body["reply_markup"] = reply_markup
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(f"{tg_base}/sendMessage", json=body)
                if resp.status_code >= 500:
                    return "pending", self._sanitize_error(f"Telegram server error: HTTP {resp.status_code}")
                if resp.status_code >= 400:
                    return "failed", self._sanitize_error(f"Telegram API error ({resp.status_code})")
                if not resp.json().get("ok"):
                    return "failed", "Telegram API returned ok=false"
                return "published", None
        except httpx.HTTPError as exc:
            return "pending", self._sanitize_error(f"Telegram transport error: {exc}")

    def _send_tg_message(self, chat_id: int | str, text: str) -> tuple[str, str | None]:
        return self._send_tg_message_with_markup(chat_id, text)

    def _deliver_delivery_taken(self, event: dict[str, Any]) -> tuple[str, str | None]:
        payload = event.get("payload") or {}
        buyer_id = payload.get("buyer_id")
        order_id = payload.get("order_id")
        if not buyer_id:
            return "failed", "Missing buyer_id in delivery.taken payload"
        return self._send_tg_message(buyer_id, f"Вашу заявку на отгрузку #{order_id} взял грузчик.")

    def _deliver_delivery_started(self, event: dict[str, Any]) -> tuple[str, str | None]:
        payload = event.get("payload") or {}
        buyer_id = payload.get("buyer_id")
        order_id = payload.get("order_id")
        if not buyer_id:
            return "failed", "Missing buyer_id in delivery.started payload"
        return self._send_tg_message(buyer_id, f"🚚 Грузчик начал отгрузку по вашей заявке #{order_id}!")

    def _deliver_delivery_completed(self, event: dict[str, Any]) -> tuple[str, str | None]:
        if not self.bot_token or not self.bot_token.strip():
            return "failed", "BOT_TOKEN is not configured"
        payload = event.get("payload") or {}
        buyer_id = payload.get("buyer_id")
        order_id = payload.get("order_id")
        photo_done = str(payload.get("photo_done") or "").strip()
        comment_done = str(payload.get("comment_done") or "").strip()
        if not buyer_id:
            return "failed", "Missing buyer_id in delivery.completed payload"
        caption = f"🎉 Ваша заявка #{order_id} выполнена!"
        if comment_done:
            caption += f"\nКомментарий грузчика: {comment_done}"
        if not photo_done or photo_done.startswith("/api/v1/"):
            return self._send_tg_message(buyer_id, caption)
        tg_base = f"https://api.telegram.org/bot{self.bot_token}"
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(
                    f"{tg_base}/sendPhoto",
                    json={"chat_id": buyer_id, "photo": photo_done, "caption": caption},
                )
                if resp.status_code >= 500:
                    return "pending", self._sanitize_error(f"Telegram server error: HTTP {resp.status_code}")
                if resp.status_code >= 400:
                    return "failed", self._sanitize_error(f"Telegram API error ({resp.status_code})")
                if not resp.json().get("ok"):
                    return "failed", "Telegram API returned ok=false"
                return "published", None
        except httpx.HTTPError as exc:
            return "pending", self._sanitize_error(f"Telegram transport error: {exc}")

    def _deliver_subscription_purchased(self, event: dict[str, Any]) -> tuple[str, str | None]:
        payload = event.get("payload") or {}
        sponsor_id = payload.get("sponsor_id")
        if not sponsor_id:
            return "failed", "Missing sponsor_id in subscription.purchased payload"
        plan = payload.get("plan", "")
        price = payload.get("price", 0)
        return self._send_tg_message(
            sponsor_id,
            f"🎉 Ваш реферал оформил подписку ({plan}) на {price} коинов!",
        )

    def _deliver_withdrawal_requested(self, event: dict[str, Any]) -> tuple[str, str | None]:
        admin_id = os.getenv("ADMIN_TG_ID", "").strip()
        if not admin_id:
            return "published", None
        payload = event.get("payload") or {}
        req_id = payload.get("request_id")
        coins_amount = payload.get("coins_amount")
        wallet_type = payload.get("wallet_type", "")
        return self._send_tg_message(
            admin_id,
            f"💸 Новая заявка на вывод #{req_id}: {coins_amount} коинов ({wallet_type})",
        )

    def _deliver_location_check_decided(self, event: dict[str, Any]) -> tuple[str, str | None]:
        payload = event.get("payload") or {}
        loader_id = payload.get("loader_id")
        if not loader_id:
            return "failed", "Missing loader_id in location_check.decided payload"
        decision = payload.get("decision", "")
        comment = str(payload.get("comment") or "").strip()
        text = f"📍 Проверка точки #{payload.get('check_id')}: решение — {decision}."
        if comment:
            text += f"\nКомментарий: {comment}"
        return self._send_tg_message(loader_id, text)

    def _deliver_referral_alert(self, event: dict[str, Any], event_type: str) -> tuple[str, str | None]:
        payload = event.get("payload") or {}
        user_id = payload.get("user_id")
        if not user_id:
            return "failed", f"Missing user_id in {event_type} payload"
        title = str(payload.get("title") or "").strip()
        body = str(payload.get("body") or "").strip()
        if title and body:
            text = f"{title}\n\n{body}"
        elif title:
            text = title
        elif body:
            text = body
        else:
            text = "Уведомление по реферальной программе"
        return self._send_tg_message(user_id, text)

    def _build_survey_markup(
        self,
        path: str,
        button_text: str = "📊 Смотреть результаты",
    ) -> dict[str, Any] | None:
        webapp_base = (os.getenv("MINIAPP_URL") or os.getenv("WEBAPP_URL") or "").strip()
        if webapp_base:
            return {
                "inline_keyboard": [
                    [
                        {
                            "text": button_text,
                            "web_app": {"url": f"{webapp_base.rstrip('/')}{path}"},
                        }
                    ]
                ]
            }
        if self.link_bot:
            return {
                "inline_keyboard": [[{"text": "🤖 Открыть в боте", "url": self.link_bot}]]
            }
        return None

    def _deliver_survey_seller_assigned(self, event: dict[str, Any]) -> tuple[str, str | None]:
        payload = event.get("payload") or {}
        seller_id = payload.get("seller_id")
        if not seller_id:
            return "failed", "Missing seller_id"
        if not self.bot_token or not self.bot_token.strip():
            return "failed", "BOT_TOKEN is not configured"
        product_name = str(payload.get("product_name") or "").strip()
        category_name = str(payload.get("category_name") or "").strip()
        lines = [
            "🔔 Новый онлайн-запрос покупателя!",
            "",
            f"Товар: {product_name}",
        ]
        if category_name:
            lines.append(f"Категория: {category_name}")
        lines.append("⏱ Ответьте в течение 30 минут.")
        text = "\n".join(lines)

        reply_markup = self._build_survey_markup(
            "/seller/requests",
            button_text="📩 Открыть запросы",
        )
        return self._send_tg_message_with_markup(seller_id, text, reply_markup)

    def _deliver_chat_message_received(self, event: dict[str, Any]) -> tuple[str, str | None]:
        payload = event.get("payload") or {}
        recipient_id = payload.get("recipient_id")
        room_id = payload.get("room_id")
        if not recipient_id or not room_id:
            return "failed", "Missing recipient_id or room_id"
        if not self.bot_token or not self.bot_token.strip():
            return "failed", "BOT_TOKEN is not configured"
        sender_name = str(payload.get("sender_name") or "Участник").strip()
        preview = str(payload.get("body_preview") or "").strip()
        text = f"💬 Новое сообщение от {sender_name}\n\n{preview}" if preview else f"💬 Новое сообщение от {sender_name}"
        reply_markup = self._build_survey_markup(
            f"/chats/{room_id}",
            button_text="💬 Открыть чат",
        )
        return self._send_tg_message_with_markup(recipient_id, text, reply_markup)

    def _deliver_survey_queued(self, event: dict[str, Any]) -> tuple[str, str | None]:
        payload = event.get("payload") or {}
        buyer_id = payload.get("buyer_id")
        if not buyer_id:
            return "failed", "Missing buyer_id"
        markup = self._build_survey_markup(
            f"/surveys/{payload['survey_id']}/results", button_text="Смотреть опрос"
        )
        return self._send_tg_message_with_markup(
            buyer_id, f"{payload['title']}\n\n{payload['body']}", markup
        )

    def _process_survey_outbox(self) -> int:
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"{self.core_base_url}/internal/v1/surveys/outbox/process",
                headers=self._core_headers(),
            )
            resp.raise_for_status()
            result = resp.json()
            events = list(result.get("events", []))

        for event in events:
            buyer_id = event.get("buyer_id")
            survey_id = event.get("survey_id")
            event_type = event.get("event_type")
            product_name = str(event.get("product_name") or "").strip()
            answered_count = event.get("answered_count", 0)
            total_assignments = event.get("total_assignments", 0)
            if not buyer_id:
                continue
            if event_type == "survey.final_results":
                text = (
                    "✅ Онлайн-опрос завершён!\n\n"
                    f"Товар: {product_name}\n"
                    f"Получено ответов: {answered_count} из {total_assignments}"
                )
                button_text = "📊 Смотреть результаты"
            elif event_type == "survey.intermediate_results":
                text = (
                    "⏳ Промежуточные результаты опроса\n\n"
                    f"Товар: {product_name}\n"
                    f"Уже ответили: {answered_count} из {total_assignments}"
                )
                button_text = "📊 Смотреть ответы"
            else:
                continue
            reply_markup = self._build_survey_markup(
                f"/surveys/{survey_id}/results",
                button_text=button_text,
            )
            self._send_tg_message_with_markup(buyer_id, text, reply_markup)
        return len(events) + int(result.get("dispatched_count", 0))

    def run_once(self, limit: int = 10) -> int:
        events = self.claim_events(limit=limit)
        for event in events:
            status, error = self.deliver_event(event)
            self.report_result(event["id"], status=status, error=error)
        processed = len(events)
        try:
            processed += self._process_survey_outbox()
        except Exception:
            logger.exception("Failed to process survey outbox")
        return processed
