"""Клиент Avito API: токен (client_credentials), сведения о чате, отправка сообщения, подписка на вебхук.

В режиме эмулятора те же запросы идут во встроенный эмулятор (/emulator/avito), формат ответов совпадает.
"""
from __future__ import annotations

import time

from ..config import settings
from . import http

EMU_CLIENT_ID = "demo-client"
EMU_CLIENT_SECRET = "demo-secret"
EMU_SELLER_ID = "100500"


class AvitoError(Exception):
    pass


class AvitoClient:
    _tokens: dict[str, tuple[str, float]] = {}

    def __init__(self, cfg: dict):
        self.emulated = (cfg.get("avito_mode") or settings.avito_mode) != "real"
        if self.emulated:
            self.base = "/emulator/avito"
            self.client_id, self.secret, self.user_id = EMU_CLIENT_ID, EMU_CLIENT_SECRET, EMU_SELLER_ID
        else:
            self.base = settings.avito_api_url.rstrip("/")
            self.client_id = cfg.get("avito_client_id", "")
            self.secret = cfg.get("avito_client_secret", "")
            self.user_id = str(cfg.get("avito_user_id", ""))

    def _http(self):
        return http.client("avito", emulated=self.emulated)

    async def token(self, force: bool = False) -> str:
        if not self.emulated and not (self.client_id and self.secret):
            raise AvitoError("Не заданы client_id и client_secret Авито")
        key = f"{self.base}|{self.client_id}"
        cached = self._tokens.get(key)
        if cached and cached[1] > time.time() + 60 and not force:
            return cached[0]
        async with self._http() as c:
            r = await c.post(f"{self.base}/token", data={"grant_type": "client_credentials",
                                                         "client_id": self.client_id,
                                                         "client_secret": self.secret})
        if r.status_code != 200:
            raise AvitoError(f"Авито не выдал токен: HTTP {r.status_code} {r.text[:200]}")
        d = r.json()
        self._tokens[key] = (d["access_token"], time.time() + int(d.get("expires_in", 3600)))
        return d["access_token"]

    async def _req(self, method: str, path: str, **kw) -> dict:
        for attempt in (1, 2):
            tok = await self.token(force=attempt == 2)
            async with self._http() as c:
                r = await c.request(method, f"{self.base}{path}", headers={"Authorization": f"Bearer {tok}"}, **kw)
            if r.status_code == 401 and attempt == 1:
                continue  # токен протух раньше срока - берём новый
            if r.status_code >= 400:
                raise AvitoError(f"Авито {method} {path}: HTTP {r.status_code} {r.text[:200]}")
            return r.json() if r.content else {}
        raise AvitoError("Авито: не удалось авторизоваться")

    async def me(self) -> dict:
        return await self._req("GET", "/core/v1/accounts/self")

    async def chat(self, chat_id: str) -> dict:
        """Объявление и участники чата: название, цена, ссылка, имя покупателя."""
        d = await self._req("GET", f"/messenger/v2/accounts/{self.user_id}/chats/{chat_id}")
        item = (d.get("context") or {}).get("value") or {}
        price = item.get("price") or 0
        if not price and item.get("price_string"):
            digits = "".join(ch for ch in item["price_string"] if ch.isdigit())
            price = int(digits) if digits else 0
        buyer = next((u for u in d.get("users", []) if str(u.get("id")) != self.user_id), {})
        return {"item_id": str(item.get("id", "")), "item_title": item.get("title", ""),
                "item_price": int(price), "item_url": item.get("url", ""),
                "buyer_id": str(buyer.get("id", "")), "buyer_name": buyer.get("name", "")}

    async def send(self, chat_id: str, text: str) -> str:
        d = await self._req("POST", f"/messenger/v1/accounts/{self.user_id}/chats/{chat_id}/messages",
                            json={"message": {"text": text}, "type": "text"})
        return str(d.get("id", ""))

    async def mark_read(self, chat_id: str) -> None:
        await self._req("POST", f"/messenger/v1/accounts/{self.user_id}/chats/{chat_id}/read")

    async def subscribe(self, url: str) -> None:
        await self._req("POST", "/messenger/v3/webhook", json={"url": url})
