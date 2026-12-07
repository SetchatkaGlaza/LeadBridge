"""Входящие вебхуки: Авито (Messenger API v3) и, по желанию, Telegram (вместо опроса getUpdates)."""
from __future__ import annotations

import hmac

from fastapi import APIRouter, HTTPException, Request

from ..config import settings
from ..services import pipeline, tgbot

router = APIRouter(tags=["вебхуки"])


def _check(secret: str) -> None:
    if not hmac.compare_digest(secret.encode(), settings.get_webhook_secret().encode()):
        raise HTTPException(404, "Not found")


@router.post("/api/avito/webhook/{secret}")
async def avito_webhook(secret: str, request: Request):
    """Адрес для POST /messenger/v3/webhook. Секрет в адресе защищает от чужих запросов:
    Авито не подписывает вебхуки. Отвечаем сразу, обработка идёт в очереди."""
    _check(secret)
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        raise HTTPException(400, "Ожидается JSON") from None
    result = await pipeline.intake(body if isinstance(body, dict) else {})
    return {"ok": True, "result": result}


@router.post("/api/telegram/webhook/{secret}")
async def telegram_webhook(secret: str, request: Request):
    _check(secret)
    upd = await request.json()
    result = await tgbot.handle_update(upd if isinstance(upd, dict) else {})
    return {"ok": True, "result": result}
