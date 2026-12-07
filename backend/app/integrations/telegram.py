"""Telegram Bot API: уведомления с кнопками, ответы менеджера, опрос getUpdates."""
from __future__ import annotations

import logging

from ..config import settings
from . import http

log = logging.getLogger("leadbridge.tg")


class TelegramError(Exception):
    def __init__(self, text: str, code: int = 0, retry: bool = False):
        super().__init__(text)
        self.code, self.retry = code, retry


class Telegram:
    def __init__(self, token: str):
        self.token = (token or "").strip()

    @property
    def enabled(self) -> bool:
        return bool(self.token)

    async def call(self, method: str, payload: dict | None = None, timeout: float | None = None) -> dict | list | bool:
        base = settings.tg_api_url.rstrip("/")
        async with http.client("telegram") as c:
            try:
                r = await c.post(f"{base}/bot{self.token}/{method}", json=payload or {},
                                 timeout=timeout or settings.http_timeout)
            except Exception as exc:  # noqa: BLE001
                raise TelegramError(f"Telegram недоступен: {exc}", retry=True) from exc
        try:
            data = r.json()
        except ValueError:
            raise TelegramError(f"Telegram: HTTP {r.status_code}", r.status_code, retry=r.status_code >= 500) from None
        if not data.get("ok"):
            desc = data.get("description", "ошибка")
            code = int(data.get("error_code") or r.status_code)
            raise TelegramError(f"Telegram: {desc}", code, retry=code == 429 or code >= 500)
        return data["result"]

    async def send(self, chat_id: str, text: str, buttons: list[list[dict]] | None = None,
                   reply_to: int | None = None) -> int:
        payload: dict = {"chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}
        if buttons:
            payload["reply_markup"] = {"inline_keyboard": buttons}
        if reply_to:
            payload["reply_parameters"] = {"message_id": reply_to, "allow_sending_without_reply": True}
        res = await self.call("sendMessage", payload)
        return int(res["message_id"])  # type: ignore[index]

    async def edit_buttons(self, chat_id: str, message_id: int, buttons: list[list[dict]] | None) -> None:
        try:
            await self.call("editMessageReplyMarkup", {"chat_id": chat_id, "message_id": message_id,
                                                       "reply_markup": {"inline_keyboard": buttons or []}})
        except TelegramError as exc:
            log.info("Не удалось обновить кнопки: %s", exc)

    async def answer_callback(self, callback_id: str, text: str) -> None:
        try:
            await self.call("answerCallbackQuery", {"callback_query_id": callback_id, "text": text[:190]})
        except TelegramError:
            pass

    async def me(self) -> dict:
        return await self.call("getMe")  # type: ignore[return-value]

    async def updates(self, offset: int, timeout: int = 25) -> list[dict]:
        return await self.call("getUpdates", {"offset": offset, "timeout": timeout,
                                              "allowed_updates": ["message", "callback_query"]},
                               timeout=timeout + 10)  # type: ignore[return-value]

    async def delete_webhook(self) -> None:
        await self.call("deleteWebhook", {"drop_pending_updates": False})


def chat_ids(raw: str) -> list[str]:
    return [x.strip() for x in str(raw or "").replace(";", ",").split(",") if x.strip()]
