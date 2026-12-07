"""Бот менеджера: ответы на сообщения (Reply) уходят клиенту в Авито, кнопки карточек, команды /start и /stats.

Обновления берутся опросом getUpdates (не нужен публичный адрес и HTTPS). Один токен - один процесс:
если тот же токен опрашивает кто-то ещё, Telegram вернёт 409, и мы подождём.
"""
from __future__ import annotations

import asyncio
import html
import logging
from datetime import timedelta

from sqlalchemy import func, select

from ..db import session_scope
from ..integrations.telegram import Telegram, TelegramError, chat_ids
from ..models import Dialog, Lead, Message, TgFeed, TgLink, utcnow
from . import pipeline, store
from .events import log_event

log = logging.getLogger("leadbridge.tgbot")
HELP = ("Я пересылаю сюда сообщения покупателей с Авито.\n\n"
        "↩️ Чтобы ответить клиенту - нажмите «Ответить» на его сообщении и напишите текст.\n"
        "✅ «Отправить черновик» - отправит готовый ответ одним нажатием.\n"
        "/stats - заявки за сегодня.")


async def _config() -> tuple[Telegram, list[str]]:
    async with session_scope() as s:
        cfg = await store.integrations(s)
    return Telegram(cfg.get("tg_bot_token", "")), chat_ids(cfg.get("tg_chat_id", ""))


async def stats_text() -> str:
    since = utcnow() - timedelta(hours=24)
    async with session_scope() as s:
        total = await s.scalar(select(func.count(Dialog.id)).where(Dialog.created_at >= since)) or 0
        rows = (await s.execute(select(Dialog.category, func.count(Dialog.id))
                                .where(Dialog.created_at >= since).group_by(Dialog.category))).all()
        waiting = await s.scalar(select(func.count(Dialog.id)).where(Dialog.unread > 0, Dialog.category != "spam")) or 0
    by = {c: n for c, n in rows}
    from .rules import CATEGORIES

    parts = [f"{CATEGORIES[c]}: {by[c]}" for c in ("order", "price", "question", "complaint", "spam") if by.get(c)]
    return (f"📊 <b>За 24 часа</b>: {total} обращений\n" + ("\n".join(parts) + "\n" if parts else "")
            + f"Ждут ответа: {waiting}")


async def handle_update(upd: dict) -> str:
    """Обработать одно обновление Telegram. Возвращает, что сделано (для тестов и журнала)."""
    tg, allowed = await _config()
    if "callback_query" in upd:
        cq = upd["callback_query"]
        chat = str(((cq.get("message") or {}).get("chat") or {}).get("id", ""))
        if chat not in allowed:
            await tg.answer_callback(cq["id"], "Нет доступа")
            return "denied"
        data = cq.get("data") or ""
        try:
            action, did = data.split(":", 1)
            did_i = int(did)
        except ValueError:
            await tg.answer_callback(cq["id"], "Готово")
            return "noop"
        result = await pipeline.manager_action(did_i, action, "telegram")
        await tg.answer_callback(cq["id"], result)
        msg = cq.get("message") or {}
        if msg.get("message_id"):
            done = {"d": "✅ Черновик отправлен", "w": "🙋 В работе", "s": "🚫 Спам"}.get(action, "Готово")
            await tg.edit_buttons(chat, msg["message_id"], [[{"text": done, "callback_data": "x:0"}]])
        return f"action:{action}"

    msg = upd.get("message") or {}
    chat = str((msg.get("chat") or {}).get("id", ""))
    text = (msg.get("text") or "").strip()
    if not chat:
        return "ignored"
    if text.startswith("/start"):
        if chat in allowed:
            await tg.send(chat, "👋 LeadBridge подключён.\n\n" + HELP)
        else:
            await tg.send(chat, f"Ваш chat_id: <code>{html.escape(chat)}</code>\n"
                                "Впишите его в LeadBridge → Подключения → Telegram, чтобы получать заявки.")
        return "start"
    if chat not in allowed:
        return "denied"
    if text.startswith("/stats"):
        await tg.send(chat, await stats_text())
        return "stats"
    if text.startswith("/help"):
        await tg.send(chat, HELP)
        return "help"
    reply_to = (msg.get("reply_to_message") or {}).get("message_id")
    if not reply_to:
        await tg.send(chat, "Чтобы ответить клиенту, нажмите «Ответить» (Reply) на его сообщении.",
                      reply_to=msg.get("message_id"))
        return "no-reply"
    async with session_scope() as s:
        link = await s.scalar(select(TgLink).where(TgLink.tg_chat_id == chat, TgLink.tg_message_id == reply_to))
        dialog_id = link.dialog_id if link else None
    if dialog_id is None:
        await tg.send(chat, "Не нашёл диалог для этого сообщения. Ответьте на карточку заявки.",
                      reply_to=msg.get("message_id"))
        return "unknown"
    if not text:
        await tg.send(chat, "Пока умею пересылать только текст.", reply_to=msg.get("message_id"))
        return "non-text"
    await pipeline.manager_reply(dialog_id, text, "telegram")
    async with session_scope() as s:
        lead = await s.scalar(select(Lead).where(Lead.dialog_id == dialog_id))
        who = lead.name if lead and lead.name else "клиенту"
    await tg.send(chat, f"📨 Отправляю {html.escape(who)} в Авито…", reply_to=msg.get("message_id"))
    return "reply"


async def poller() -> None:
    """Фоновый опрос getUpdates. Если токен поменяли в админке - подхватываем без перезапуска."""
    offset, token_seen = 0, None
    while True:
        tg, _ = await _config()
        if not tg.enabled:
            await asyncio.sleep(5)
            continue
        if tg.token != token_seen:
            token_seen, offset = tg.token, 0
            try:
                await tg.delete_webhook()  # getUpdates не работает, пока у бота задан вебхук
                me = await tg.me()
                log.info("Telegram-бот @%s: жду ответов менеджера", me.get("username"))
            except TelegramError as exc:
                log.warning("Telegram: %s", exc)
                await asyncio.sleep(15)
                token_seen = None
                continue
        try:
            for upd in await tg.updates(offset):
                offset = max(offset, int(upd["update_id"]) + 1)
                try:
                    await handle_update(upd)
                except Exception:  # noqa: BLE001
                    log.exception("Не удалось обработать обновление Telegram")
        except TelegramError as exc:
            if exc.code == 409:
                log.warning("Этот токен уже опрашивает другая программа (409). Жду 30 с")
                await asyncio.sleep(30)
            else:
                log.warning("Telegram: %s", exc)
                await asyncio.sleep(5)
        except Exception as exc:  # noqa: BLE001
            log.warning("Опрос Telegram: %s", exc)
            await asyncio.sleep(5)


async def last_message_status(dialog_id: int) -> str:
    async with session_scope() as s:
        m = await s.scalar(select(Message).where(Message.dialog_id == dialog_id).order_by(Message.id.desc()))
        return m.status if m else ""


async def note(dialog_id: int | None, text: str) -> None:
    async with session_scope() as s:
        await log_event(s, "telegram", text, "info", dialog_id)
