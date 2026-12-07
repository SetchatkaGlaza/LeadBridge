"""Общие фикстуры: временная база, клиент API, подставные Telegram, Битрикс24 и Авито (httpx.MockTransport)."""
from __future__ import annotations

import json
import os
import shutil
import tempfile

_TMP = tempfile.mkdtemp(prefix="leadbridge-test-")
os.environ["DATA_DIR"] = _TMP
# тесты никогда не берут настройки из .env разработчика
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "")
os.environ["SEED_DEMO"] = "0"
os.environ["BACKGROUND_TASKS"] = "0"
os.environ["TG_BOT_TOKEN"] = ""
os.environ["TG_CHAT_ID"] = ""
os.environ["BITRIX_WEBHOOK"] = ""
os.environ["AVITO_MODE"] = "emulator"
os.environ["JWT_SECRET"] = "test-secret-test-secret-test-secret"
os.environ["WEBHOOK_SECRET"] = "hook-secret"
os.environ["PUBLIC_URL"] = "http://test"

import httpx  # noqa: E402
import pytest  # noqa: E402
from sqlalchemy import delete  # noqa: E402

from app import models  # noqa: E402
from app.db import session_scope  # noqa: E402
from app.integrations import http  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import ITEMS  # noqa: E402
from app.services import outbox, store  # noqa: E402

HOOK = "/api/avito/webhook/hook-secret"


@pytest.fixture(scope="session", autouse=True)
async def application():
    async with app.router.lifespan_context(app):
        yield app
    shutil.rmtree(_TMP, ignore_errors=True)


@pytest.fixture(autouse=True)
async def fresh():
    """Чистая база перед каждым тестом: объявления эмулятора и подписка на вебхук."""
    http.overrides.clear()
    async with session_scope() as s:
        for m in (models.TgLink, models.TgFeed, models.Outbox, models.Event, models.Message, models.Lead,
                  models.Dialog, models.EmuMessage, models.EmuChat, models.EmuItem, models.EmuBitrixLead,
                  models.Setting):
            await s.execute(delete(m))
    async with session_scope() as s:
        for i, (title, price, img) in enumerate(ITEMS):
            s.add(models.EmuItem(id=i + 1, title=title, price=price, image=img))
        await store.put(s, "emu_webhook_url", HOOK)
    yield
    http.overrides.clear()


@pytest.fixture
async def client():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture
async def admin(client):
    r = await client.post("/api/auth/login", json={"login": "admin", "password": "admin123"})
    assert r.status_code == 200
    client.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return client


async def set_integrations(**kw) -> None:
    async with session_scope() as s:
        cur = dict(await store.get(s, "integrations") or {})
        cur.update(kw)
        await store.put(s, "integrations", cur)


async def set_behavior(**kw) -> None:
    async with session_scope() as s:
        cur = await store.get(s, "behavior")
        cur.update(kw)
        await store.put(s, "behavior", cur)


class Recorder:
    """Подставной внешний сервис: запоминает запросы и отвечает функцией handler(request, body)."""

    def __init__(self, handler):
        self.calls: list[tuple[str, dict]] = []
        self.handler = handler

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body: dict = {}
        if request.content:
            try:
                body = json.loads(request.content)
            except ValueError:
                body = dict(httpx.QueryParams(request.content.decode()))
        self.calls.append((str(request.url), body))
        return self.handler(request, body)

    def methods(self) -> list[str]:
        return [u.rsplit("/", 1)[-1] for u, _ in self.calls]


def fake_telegram() -> Recorder:
    counter = {"n": 100}

    def handler(request, body):
        method = str(request.url).rsplit("/", 1)[-1]
        if method == "getMe":
            return httpx.Response(200, json={"ok": True, "result": {"id": 1, "username": "lead_test_bot"}})
        if method == "sendMessage":
            counter["n"] += 1
            return httpx.Response(200, json={"ok": True, "result": {"message_id": counter["n"]}})
        return httpx.Response(200, json={"ok": True, "result": True})

    rec = Recorder(handler)
    http.overrides["telegram"] = httpx.MockTransport(rec)
    return rec


async def buyer(client, text: str, item_id: int = 1, name: str = "Анна", chat_id: str | None = None) -> str:
    """Покупатель пишет в эмуляторе Авито; затем выполняем очередь. Возвращает chat_id."""
    if chat_id is None:
        r = await client.post("/api/emulator/chats", json={"item_id": item_id, "buyer_name": name})
        chat_id = r.json()["id"]
    r = await client.post(f"/api/emulator/chats/{chat_id}/messages", json={"text": text})
    assert r.status_code == 200 and r.json()["webhook"] == "sent", r.text
    await outbox.run_pending()
    return chat_id
