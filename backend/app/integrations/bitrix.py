"""Битрикс24 через входящий вебхук: https://<портал>.bitrix24.ru/rest/<id>/<код>/<метод>.json

Без вебхука запросы идут во встроенный эмулятор с тем же протоколом (/emulator/bitrix/rest/...).
Методы: crm.lead.add / update / get, crm.timeline.comment.add, crm.status.list / add, im.notify.system.add.
"""
from __future__ import annotations

import asyncio
import re
from urllib.parse import urlparse

from ..config import settings
from . import http

EMU_WEBHOOK = "/emulator/bitrix/rest/1/demo-webhook/"


class BitrixError(Exception):
    def __init__(self, code: str, text: str, retry: bool = False):
        super().__init__(f"{code}: {text}" if code else text)
        self.code, self.retry = code, retry


def valid_webhook(url: str) -> bool:
    return bool(re.match(r"^https://[\w.-]+/rest/\d+/[\w]+/?$", url.strip()))


class Bitrix:
    def __init__(self, webhook: str = ""):
        self.webhook = (webhook or "").strip()
        self.emulated = not self.webhook
        self.base = EMU_WEBHOOK if self.emulated else self.webhook.rstrip("/") + "/"

    @property
    def user_id(self) -> int:
        m = re.search(r"/rest/(\d+)/", self.base)
        return int(m.group(1)) if m else 1

    def lead_url(self, lead_id: str | int) -> str:
        if self.emulated:
            return f"{settings.base_url}/bitrix/lead/{lead_id}"
        u = urlparse(self.base)
        return f"{u.scheme}://{u.netloc}/crm/lead/details/{lead_id}/"

    async def call(self, method: str, params: dict | None = None):
        """Один вызов REST. Лимит Битрикс24 - 2 запроса в секунду: при QUERY_LIMIT_EXCEEDED ждём и повторяем."""
        for attempt in range(3):
            async with http.client("bitrix", emulated=self.emulated) as c:
                try:
                    r = await c.post(f"{self.base}{method}.json", json=params or {})
                except Exception as exc:  # noqa: BLE001
                    raise BitrixError("NETWORK", f"Битрикс24 недоступен: {exc}", retry=True) from exc
            try:
                data = r.json()
            except ValueError:
                raise BitrixError(f"HTTP_{r.status_code}", r.text[:200] or "пустой ответ",
                                  retry=r.status_code >= 500) from None
            if isinstance(data, dict) and data.get("error"):
                code = str(data["error"])
                if code == "QUERY_LIMIT_EXCEEDED" and attempt < 2:
                    await asyncio.sleep(1.0 + attempt)
                    continue
                raise BitrixError(code, _human(code, data.get("error_description", "")),
                                  retry=code in ("QUERY_LIMIT_EXCEEDED", "INTERNAL_SERVER_ERROR") or r.status_code >= 500)
            if r.status_code >= 400:
                raise BitrixError(f"HTTP_{r.status_code}", r.text[:200], retry=r.status_code >= 500)
            return data.get("result") if isinstance(data, dict) else data
        raise BitrixError("QUERY_LIMIT_EXCEEDED", "Превышен лимит запросов", retry=True)

    async def check(self) -> dict:
        """Проверка вебхука: кто владелец и есть ли права crm (и im - для уведомлений)."""
        prof = await self.call("profile")
        scopes = await self.call("scope")
        name = " ".join(x for x in (prof.get("NAME"), prof.get("LAST_NAME")) if x) if isinstance(prof, dict) else ""
        return {"user": name or "пользователь", "scopes": scopes or [], "crm": "crm" in (scopes or []),
                "im": "im" in (scopes or []), "emulated": self.emulated}

    async def ensure_source(self, code: str = "AVITO", name: str = "Авито") -> str:
        """Создать источник «Авито» в справочнике CRM, если его ещё нет. Возвращает STATUS_ID источника."""
        rows = await self.call("crm.status.list", {"filter": {"ENTITY_ID": "SOURCE"}})
        for r in rows or []:
            if r.get("STATUS_ID") == code or (r.get("NAME") or "").strip().lower() == name.lower():
                return r["STATUS_ID"]
        await self.call("crm.status.add", {"fields": {"ENTITY_ID": "SOURCE", "STATUS_ID": code, "NAME": name, "SORT": 15}})
        return code


def _human(code: str, desc: str) -> str:
    hints = {
        "INVALID_CREDENTIALS": "неверный код вебхука или вебхук удалён",
        "insufficient_scope": "у вебхука нет нужных прав (нужны crm и im)",
        "ACCESS_DENIED": "REST недоступен: на портале нужна подписка «Маркетплейс» (или включите демо)",
        "PAYMENT_REQUIRED": "REST недоступен на текущем тарифе: включите демо «BitrixGPT + Маркетплейс»",
        "QUERY_LIMIT_EXCEEDED": "превышен лимит 2 запроса в секунду",
        "NO_AUTH_FOUND": "вебхук не найден",
        "ERROR_METHOD_NOT_FOUND": "метод не найден (проверьте права вебхука)",
    }
    h = hints.get(code)
    return f"{desc} ({h})" if desc and h else (desc or h or code)
