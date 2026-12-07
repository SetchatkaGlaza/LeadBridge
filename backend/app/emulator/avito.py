"""Эмулятор Авито.

1) /emulator/avito/... - те же методы, что у api.avito.ru (токен, чат, отправка сообщения, подписка на вебхук).
   LeadBridge ходит сюда тем же кодом, что и в настоящий Авито.
2) /api/emulator/... - API страницы «покупателя» (/avito): объявления, чаты, отправка сообщений.
   Каждое сообщение покупателя уходит вебхуком в формате Messenger API v3 - как от настоящего Авито.

Работает только в режиме эмулятора: в боевом режиме (AVITO_MODE=real) все адреса отвечают 404.
"""
from __future__ import annotations

import asyncio
import logging
import secrets
import time
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from ..config import settings
from ..db import session_scope
from ..integrations import http
from ..integrations.avito import EMU_CLIENT_ID, EMU_CLIENT_SECRET, EMU_SELLER_ID
from ..models import EmuChat, EmuItem, EmuMessage, Setting, utcnow
from ..services import store

log = logging.getLogger("leadbridge.emu.avito")


def _iso(d: datetime) -> str:
    """SQLite отдаёт время без пояса: помечаем как UTC, иначе браузер покажет его как местное."""
    return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).isoformat()

api = APIRouter(prefix="/emulator/avito", tags=["эмулятор Авито (API)"])
ui = APIRouter(prefix="/api/emulator", tags=["эмулятор Авито (страница покупателя)"])
_TOKENS: dict[str, float] = {}
_bg: set[asyncio.Task] = set()


async def emulator_on() -> None:
    async with session_scope() as s:
        cfg = await store.integrations(s)
    if not cfg.emulator:
        raise HTTPException(404, "Эмулятор выключен: включён боевой режим Авито")


def _auth(request: Request) -> None:
    h = request.headers.get("authorization", "")
    tok = h[7:] if h.lower().startswith("bearer ") else ""
    if _TOKENS.get(tok, 0) < time.time():
        raise HTTPException(401, {"error": {"code": 401, "message": "Unauthorized"}})


def item_url(item_id: int) -> str:
    return f"{settings.base_url}/avito?item={item_id}"


# --- API как у Авито ---------------------------------------------------------------------------

@api.post("/token", dependencies=[Depends(emulator_on)])
async def token(grant_type: str = Form(...), client_id: str = Form(...), client_secret: str = Form(...)):
    if grant_type != "client_credentials" or client_id != EMU_CLIENT_ID or client_secret != EMU_CLIENT_SECRET:
        raise HTTPException(400, {"error": "invalid_client"})
    tok = secrets.token_urlsafe(24)
    _TOKENS[tok] = time.time() + 86400
    return {"access_token": tok, "expires_in": 86400, "token_type": "Bearer"}


@api.get("/core/v1/accounts/self", dependencies=[Depends(emulator_on)])
async def account_self(request: Request):
    _auth(request)
    return {"id": int(EMU_SELLER_ID), "name": settings.company_name, "email": "shop@example.ru",
            "profile_url": f"{settings.base_url}/avito"}


@api.get("/messenger/v2/accounts/{uid}/chats/{chat_id}", dependencies=[Depends(emulator_on)])
async def get_chat(uid: str, chat_id: str, request: Request):
    _auth(request)
    async with session_scope() as s:
        chat = await s.get(EmuChat, chat_id)
        if chat is None or uid != EMU_SELLER_ID:
            raise HTTPException(404, {"error": {"code": 404, "message": "chat not found"}})
        item = await s.get(EmuItem, chat.item_id)
    return {
        "id": chat.id, "created": int(chat.created_at.timestamp()), "updated": int(chat.updated_at.timestamp()),
        "context": {"type": "item", "value": {
            "id": item.id, "title": item.title, "price_string": f"{item.price:,} ₽".replace(",", " "),
            "url": item_url(item.id), "status_id": 1, "location": {"title": item.city}}},
        "users": [{"id": int(EMU_SELLER_ID), "name": settings.company_name},
                  {"id": int(chat.buyer_id), "name": chat.buyer_name}],
    }


class SendBody(BaseModel):
    message: dict
    type: str = "text"


@api.post("/messenger/v1/accounts/{uid}/chats/{chat_id}/messages", dependencies=[Depends(emulator_on)])
async def send_message(uid: str, chat_id: str, body: SendBody, request: Request):
    _auth(request)
    text = str(body.message.get("text") or "").strip()
    if not text:
        raise HTTPException(400, {"error": {"code": 400, "message": "empty text"}})
    async with session_scope() as s:
        chat = await s.get(EmuChat, chat_id)
        if chat is None or uid != EMU_SELLER_ID:
            raise HTTPException(404, {"error": {"code": 404, "message": "chat not found"}})
        m = EmuMessage(id=uuid.uuid4().hex, chat_id=chat_id, author_id=EMU_SELLER_ID, text=text)
        s.add(m)
        chat.updated_at = utcnow()
        await s.flush()
        payload = _webhook_payload(m, chat)
        created = int(m.created_at.timestamp()) if m.created_at else int(time.time())
    if settings.background_tasks:
        # настоящий Авито присылает вебхук и о сообщениях продавца - LeadBridge должен их отсеять
        t = asyncio.create_task(_dispatch_later(payload, 0.5))
        _bg.add(t)
        t.add_done_callback(_bg.discard)
    return {"id": m.id, "content": {"text": text}, "created": created, "direction": "out", "type": "text"}


@api.post("/messenger/v1/accounts/{uid}/chats/{chat_id}/read", dependencies=[Depends(emulator_on)])
async def read_chat(uid: str, chat_id: str, request: Request):
    _auth(request)
    return {"ok": True}


class HookBody(BaseModel):
    url: str


@api.post("/messenger/v3/webhook", dependencies=[Depends(emulator_on)])
async def subscribe(body: HookBody, request: Request):
    _auth(request)
    async with session_scope() as s:
        await store.put(s, "emu_webhook_url", body.url)
    return {"ok": True}


# --- отправка вебхука --------------------------------------------------------------------------

def _webhook_payload(m: EmuMessage, chat: EmuChat) -> dict:
    ts = int(time.time())
    return {
        "id": str(uuid.uuid4()), "version": "v3.0.0", "timestamp": ts,
        "payload": {"type": "message", "value": {
            "id": m.id, "chat_id": chat.id, "user_id": int(EMU_SELLER_ID), "author_id": int(m.author_id),
            "created": ts, "type": "text", "chat_type": "u2i", "content": {"text": m.text},
            "item_id": chat.item_id, "published_at": utcnow().isoformat(timespec="seconds"),
        }},
    }


async def webhook_url() -> str:
    async with session_scope() as s:
        row = await s.get(Setting, "emu_webhook_url")
        return str(row.value) if row and row.value else ""


async def dispatch(payload: dict) -> bool:
    url = await webhook_url()
    if not url:
        log.warning("Эмулятор Авито: вебхук не подписан, сообщение никуда не ушло")
        return False
    internal = url.startswith("/") or url.startswith(settings.base_url)
    path = url[len(settings.base_url):] if url.startswith(settings.base_url) else url
    try:
        async with http.client("avito-webhook", emulated=internal) as c:
            r = await c.post(path if internal else url, json=payload)
        return r.status_code == 200
    except Exception as exc:  # noqa: BLE001
        log.warning("Эмулятор Авито: вебхук не доставлен: %s", exc)
        return False


async def _dispatch_later(payload: dict, delay: float) -> None:
    await asyncio.sleep(delay)
    await dispatch(payload)


# --- страница покупателя -----------------------------------------------------------------------

def _item(i: EmuItem) -> dict:
    return {"id": i.id, "title": i.title, "price": i.price, "city": i.city, "image": i.image}


@ui.get("/state", dependencies=[Depends(emulator_on)])
async def state():
    async with session_scope() as s:
        items = (await s.scalars(select(EmuItem).order_by(EmuItem.id))).all()
        chats = (await s.scalars(select(EmuChat).order_by(EmuChat.updated_at.desc()))).all()
        last = {}
        for c in chats:
            m = await s.scalar(select(EmuMessage).where(EmuMessage.chat_id == c.id)
                               .order_by(EmuMessage.created_at.desc(), EmuMessage.id.desc()).limit(1))
            last[c.id] = m
    return {
        "seller": {"id": EMU_SELLER_ID, "name": settings.company_name},
        "items": [_item(i) for i in items],
        "chats": [{"id": c.id, "item_id": c.item_id, "buyer_id": c.buyer_id, "buyer_name": c.buyer_name,
                   "updated_at": _iso(c.updated_at),
                   "last": ({"text": last[c.id].text, "mine": last[c.id].author_id != EMU_SELLER_ID}
                            if last.get(c.id) else None)} for c in chats],
        "webhook": bool(await webhook_url()),
    }


class NewChat(BaseModel):
    item_id: int
    buyer_name: str = Field(min_length=1, max_length=60)


@ui.post("/chats", dependencies=[Depends(emulator_on)])
async def new_chat(body: NewChat):
    async with session_scope() as s:
        if await s.get(EmuItem, body.item_id) is None:
            raise HTTPException(404, "Объявление не найдено")
        n = await s.scalar(select(func.count(EmuChat.id))) or 0
        chat = EmuChat(id=f"u2i-{secrets.token_hex(6)}", item_id=body.item_id,
                       buyer_id=str(700000000 + secrets.randbelow(99999999)), buyer_name=body.buyer_name.strip())
        s.add(chat)
        await s.flush()
    log.info("Эмулятор: новый чат %s (%s), всего %s", chat.id, chat.buyer_name, n + 1)
    return {"id": chat.id, "buyer_id": chat.buyer_id}


@ui.get("/chats/{chat_id}/messages", dependencies=[Depends(emulator_on)])
async def messages(chat_id: str):
    async with session_scope() as s:
        chat = await s.get(EmuChat, chat_id)
        if chat is None:
            raise HTTPException(404, "Чат не найден")
        rows = (await s.scalars(select(EmuMessage).where(EmuMessage.chat_id == chat_id)
                                .order_by(EmuMessage.created_at, EmuMessage.id))).all()
    return [{"id": m.id, "text": m.text, "mine": m.author_id != EMU_SELLER_ID, "created_at": _iso(m.created_at),
             "webhook": m.webhook_status} for m in rows]


class BuyerMsg(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


@ui.post("/chats/{chat_id}/messages", dependencies=[Depends(emulator_on)])
async def buyer_send(chat_id: str, body: BuyerMsg):
    async with session_scope() as s:
        chat = await s.get(EmuChat, chat_id)
        if chat is None:
            raise HTTPException(404, "Чат не найден")
        m = EmuMessage(id=uuid.uuid4().hex, chat_id=chat_id, author_id=chat.buyer_id, text=body.text.strip())
        s.add(m)
        chat.updated_at = utcnow()
        await s.flush()
        payload = _webhook_payload(m, chat)
        mid = m.id
    ok = await dispatch(payload)
    async with session_scope() as s:
        m = await s.get(EmuMessage, mid)
        m.webhook_status = "sent" if ok else "failed"
    return {"id": mid, "webhook": "sent" if ok else "failed", "payload": payload}


SCENARIOS = [
    {"key": "order", "label": "Хочу купить", "buyer": "Анна",
     "text": "Здравствуйте! Шкаф ещё актуален? Хочу купить, нужна доставка в Череповец. Меня зовут Анна, мой номер +7 921 123-45-67"},
    {"key": "price", "label": "Торг", "buyer": "Дмитрий",
     "text": "Добрый день. Какая последняя цена? Готов забрать за 30 тыс, если уступите"},
    {"key": "question", "label": "Вопрос", "buyer": "Ольга",
     "text": "Подскажите, из какого материала столешница и какие размеры?"},
    {"key": "complaint", "label": "Жалоба", "buyer": "Игорь",
     "text": "Купил у вас комод на прошлой неделе - пришёл с трещиной на фасаде! Верните деньги или замените, иначе пишу претензию"},
    {"key": "spam", "label": "Спам", "buyer": "Продвижение 24",
     "text": "Заработок от 5000 в день без вложений! Продвижение объявлений, подписчики. Переходи t.me/super_dohod"},
]


@ui.get("/scenarios", dependencies=[Depends(emulator_on)])
async def scenarios():
    return SCENARIOS
