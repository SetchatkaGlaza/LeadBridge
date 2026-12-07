"""Очередь доставки (outbox): каждое действие с внешним сервисом - отдельная задача с повторами.

Входящий вебхук Авито только сохраняет сообщение и ставит задачу, поэтому Авито получает ответ 200 мгновенно,
а сбой Битрикс24 или Telegram не теряет заявку: задача повторится через 10 с, 30 с, 2 мин, 10 мин…
Внешние запросы выполняются вне транзакций базы (SQLite не блокируется, эмуляторы могут писать в базу).
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Awaitable, Callable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..db import session_scope
from ..models import Outbox, utcnow
from .events import log_event

log = logging.getLogger("leadbridge.outbox")
BACKOFF = [10, 30, 120, 600, 1800, 3600]
MAX_ATTEMPTS = len(BACKOFF) + 1
SOURCES = {"process": "system", "avito_send": "avito", "crm_sync": "bitrix", "tg_notify": "telegram"}

Handler = Callable[[dict], Awaitable[None]]
HANDLERS: dict[str, Handler] = {}
ON_FAIL: dict[str, Callable[[dict, str], Awaitable[None]]] = {}
_wake = asyncio.Event()
_lock = asyncio.Lock()


def handler(kind: str):
    def deco(fn: Handler) -> Handler:
        HANDLERS[kind] = fn
        return fn
    return deco


def on_fail(kind: str):
    def deco(fn):
        ON_FAIL[kind] = fn
        return fn
    return deco


async def enqueue(s: AsyncSession, kind: str, payload: dict, delay: float = 0, dedupe: bool = False) -> None:
    """Поставить задачу. dedupe: не ставить вторую такую же задачу для того же диалога, пока первая ждёт."""
    if dedupe and "dialog_id" in payload:
        rows = (await s.scalars(select(Outbox).where(Outbox.kind == kind, Outbox.status == "pending"))).all()
        if any(r.payload.get("dialog_id") == payload["dialog_id"] for r in rows):
            return
    s.add(Outbox(kind=kind, payload=payload, next_at=utcnow() + timedelta(seconds=delay)))
    await s.flush()


def kick() -> None:
    _wake.set()


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


async def run_pending(limit: int = 200) -> int:
    """Выполнить все задачи, срок которых наступил (включая задачи, появившиеся по ходу). Возвращает число задач."""
    done = 0
    async with _lock:
        while done < limit:
            async with session_scope() as s:
                job = await s.scalar(select(Outbox).where(Outbox.status == "pending", Outbox.next_at <= utcnow())
                                     .order_by(Outbox.id).limit(1))
                if job is None:
                    break
                job.attempts += 1
                jid, kind, payload, attempt = job.id, job.kind, dict(job.payload), job.attempts
            err, retry = "", True
            try:
                fn = HANDLERS.get(kind)
                if fn is None:
                    raise RuntimeError(f"нет обработчика для {kind}")
                await fn(payload)
            except Exception as exc:  # noqa: BLE001
                err = str(exc) or exc.__class__.__name__
                retry = bool(getattr(exc, "retry", True))
                if not isinstance(exc, (OSError,)) and exc.__class__.__name__ not in (
                        "AvitoError", "BitrixError", "TelegramError"):
                    log.exception("Задача %s #%s упала", kind, jid)
            async with session_scope() as s:
                job = await s.get(Outbox, jid)
                if job is None:
                    continue
                job.payload = dict(payload)  # обработчик может отметить, что уже сделано (для повторов)
                if not err:
                    job.status, job.done_at, job.last_error = "done", utcnow(), ""
                else:
                    job.last_error = err[:1000]
                    final = not retry or attempt >= MAX_ATTEMPTS
                    if final:
                        job.status = "failed"
                    else:
                        job.next_at = utcnow() + timedelta(seconds=BACKOFF[min(attempt - 1, len(BACKOFF) - 1)])
                    await log_event(s, SOURCES.get(kind, "system"),
                                    f"{'Ошибка' if final else 'Сбой, повторю позже'}: {err}",
                                    "error" if final else "warn", payload.get("dialog_id"),
                                    {"job": jid, "kind": kind, "attempt": attempt})
                    if final and kind in ON_FAIL:
                        await ON_FAIL[kind](payload, err)
            done += 1
    return done


async def retry(job_id: int) -> bool:
    async with session_scope() as s:
        job = await s.get(Outbox, job_id)
        if job is None or job.status == "done":
            return False
        job.status, job.next_at = "pending", utcnow()
        job.attempts = max(0, job.attempts - 1)
    kick()
    return True


async def worker() -> None:
    log.info("Очередь доставки запущена")
    while True:
        try:
            await run_pending()
        except Exception:  # noqa: BLE001
            log.exception("Сбой очереди доставки")
        try:
            await asyncio.wait_for(_wake.wait(), timeout=2.0)
        except (asyncio.TimeoutError, TimeoutError):
            pass
        _wake.clear()


def enabled() -> bool:
    return settings.background_tasks
