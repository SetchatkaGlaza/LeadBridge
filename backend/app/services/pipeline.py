"""Сердце LeadBridge: сообщение из Авито -> разбор -> автоответ -> лид в Битрикс24 -> карточка в Telegram.

Шаги выполняются задачами очереди (outbox), поэтому каждый можно повторить отдельно.
"""
from __future__ import annotations

import html
from datetime import timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..config import settings
from ..db import session_scope
from ..integrations.avito import AvitoClient, AvitoError
from ..integrations.bitrix import Bitrix
from ..integrations.telegram import Telegram, chat_ids
from ..models import Dialog, Lead, Message, TgFeed, TgLink, utcnow
from . import outbox, rules, store
from .events import log_event
from .templates import render

PRIORITY = {"spam": 0, "question": 1, "price": 2, "order": 3, "complaint": 4}
LEAD_STATUS_TO_B24 = {"new": "NEW", "work": "IN_PROCESS", "won": "PROCESSED", "lost": "JUNK", "spam": "JUNK"}
CAT_EMOJI = {"order": "🟢", "price": "💰", "complaint": "🔴", "question": "🔵", "spam": "⚪"}
NON_TEXT = {"image": "[фото]", "voice": "[голосовое сообщение]", "file": "[файл]", "location": "[геопозиция]",
            "link": "[ссылка]", "item": "[объявление]", "call": "[звонок]", "video": "[видео]"}


def _aware(d):
    return d if d is None or d.tzinfo else d.replace(tzinfo=timezone.utc)


# --- 1. Вебхук Авито ------------------------------------------------------------------------------

async def intake(body: dict) -> str:
    """Принять вебхук Messenger API v3. Возвращает, что сделано (для журнала и тестов)."""
    p = body.get("payload") or {}
    if p.get("type") != "message":
        return "ignored:type"
    v = p.get("value") or {}
    chat_id, msg_id = str(v.get("chat_id") or ""), str(v.get("id") or "")
    author = str(v.get("author_id") if v.get("author_id") is not None else "")
    if not chat_id or not msg_id:
        return "ignored:bad"
    mtype = v.get("type") or "text"
    text = ((v.get("content") or {}).get("text") or "").strip() if mtype == "text" else NON_TEXT.get(mtype, f"[{mtype}]")
    if not text:
        return "ignored:empty"
    async with session_scope() as s:
        cfg = await store.integrations(s)
        own = AvitoClient(cfg).user_id
        if author in ("", "0"):
            return "ignored:system"           # системные сообщения Авито («Покупатель смотрит контакты» и т.п.)
        if await s.scalar(select(Message.id).where(Message.avito_id == msg_id)):
            return "ignored:duplicate"        # Авито может прислать вебхук повторно
        dialog = await s.scalar(select(Dialog).where(Dialog.chat_id == chat_id))
        if author == own:
            # своё сообщение: либо эхо нашего ответа, либо продавец ответил прямо из приложения Авито
            if dialog is None:
                return "ignored:own"
            recent = await s.scalar(select(Message).where(
                Message.dialog_id == dialog.id, Message.direction == "out", Message.text == text,
                Message.created_at >= utcnow() - timedelta(minutes=5)))
            if recent is not None:
                if not recent.avito_id:
                    recent.avito_id = msg_id
                return "ignored:echo"
            s.add(Message(dialog_id=dialog.id, avito_id=msg_id, direction="out", author="manager", via="avito",
                          text=text))
            dialog.last_text, dialog.last_at, dialog.unread = text, utcnow(), 0
            await log_event(s, "avito", "Продавец ответил из приложения Авито", dialog_id=dialog.id)
            await outbox.enqueue(s, "crm_sync", {"dialog_id": dialog.id}, dedupe=True)
            outbox.kick()
            return "stored:own"
        if dialog is None:
            dialog = Dialog(chat_id=chat_id, avito_user_id=author, item_id=str(v.get("item_id") or ""))
            s.add(dialog)
            await s.flush()
        m = Message(dialog_id=dialog.id, avito_id=msg_id, direction="in", author="client", via="avito", text=text)
        s.add(m)
        dialog.unread += 1
        dialog.last_text, dialog.last_at = text, utcnow()
        await s.flush()
        await log_event(s, "avito", f"Новое сообщение: «{text[:80]}»", dialog_id=dialog.id)
        await outbox.enqueue(s, "process", {"message_id": m.id, "dialog_id": dialog.id})
    outbox.kick()
    return "stored"


# --- 2. Разбор сообщения ---------------------------------------------------------------------------

async def _load(s: AsyncSession, dialog_id: int) -> Dialog:
    d = await s.scalar(select(Dialog).where(Dialog.id == dialog_id)
                       .options(selectinload(Dialog.messages), selectinload(Dialog.lead)))
    if d is None:
        raise LookupError(f"диалог {dialog_id} не найден")
    return d


def collected(dialog: Dialog) -> rules.Extracted:
    data = rules.Extracted()
    for m in dialog.messages:
        if m.direction == "in":
            data = data.merge(rules.extract(m.text))
    return data


@outbox.handler("process")
async def process(payload: dict) -> None:
    mid = payload["message_id"]
    async with session_scope() as s:
        msg = await s.get(Message, mid)
        if msg is None:
            return
        dialog = await s.get(Dialog, msg.dialog_id)
        cfg = await store.integrations(s)
        need_info, chat_id = not dialog.item_title, dialog.chat_id
    info = None
    if need_info:
        try:
            info = await AvitoClient(cfg).chat(chat_id)
        except AvitoError as exc:
            async with session_scope() as s:
                await log_event(s, "avito", f"Не удалось получить объявление чата: {exc}", "warn", msg.dialog_id)
    async with session_scope() as s:
        dialog = await _load(s, msg.dialog_id)
        msg = next(m for m in dialog.messages if m.id == mid)
        if info:
            dialog.item_id = info["item_id"] or dialog.item_id
            dialog.item_title, dialog.item_price, dialog.item_url = info["item_title"], info["item_price"], info["item_url"]
            dialog.client_name = info["buyer_name"] or dialog.client_name
        keywords = await store.get(s, "keywords")
        templates = await store.get(s, "templates")
        behavior = await store.get(s, "behavior")
        wh = await store.get(s, "work_hours")

        c = rules.classify(msg.text, keywords)
        incoming = [m for m in dialog.messages if m.direction == "in"]
        first = len(incoming) == 1
        prev = dialog.category
        if first:
            dialog.category, dialog.confidence = c.category, c.confidence
        elif c.scores.get(c.category, 0) > 0 and c.category != "spam" and (
                prev == "spam" or PRIORITY[c.category] > PRIORITY.get(prev, 1)):
            dialog.category, dialog.confidence = c.category, c.confidence  # «вопрос» перерос в заказ или жалобу
        became_complaint = not first and prev != "complaint" and dialog.category == "complaint"
        cat = dialog.category

        data = collected(dialog)
        lead = dialog.lead
        if lead is None:
            lead = Lead(dialog_id=dialog.id, title="", status="spam" if cat == "spam" else "new")
            s.add(lead)
            dialog.lead = lead
        lead.name = data.name or lead.name or dialog.client_name
        lead.phone, lead.email = data.phone or lead.phone, data.email or lead.email
        lead.budget = data.budget or lead.budget
        lead.category = cat
        if lead.status == "spam" and cat != "spam":
            lead.status = "new"
        who = data.name or dialog.client_name or "покупатель"
        lead.title = f"Авито: {dialog.item_title or 'сообщение'} - {who}"[:250]

        ctx = dict(seed=dialog.chat_id, data=data, client_name=dialog.client_name, item=dialog.item_title,
                   price=dialog.item_price, work_hours=wh, behavior=behavior)
        tpl = templates.get(cat) or {}
        dialog.draft = render(tpl.get("draft", ""), **ctx) if tpl.get("draft") else ""
        dialog.summary = rules.summary(cat, data, dialog.client_name, dialog.item_title, msg.text)

        auto_text = ""
        if behavior.get("auto_reply") and tpl.get("enabled") and tpl.get("auto") and cat != "spam" and (
                (first and not dialog.auto_replied) or became_complaint):
            auto_text = render(tpl["auto"], **ctx)
        if auto_text:
            out = Message(dialog_id=dialog.id, direction="out", author="bot", via="auto", text=auto_text,
                          status="pending")
            s.add(out)
            dialog.auto_replied = True
            await s.flush()
            await outbox.enqueue(s, "avito_send", {"message_id": out.id, "dialog_id": dialog.id},
                                 delay=float(behavior.get("auto_reply_delay") or 0))
        await log_event(s, "system", f"Тип: {rules.CATEGORIES[cat]} ({int(dialog.confidence * 100)}%)"
                        + (f", телефон {data.phone}" if data.phone else "") + (", автоответ" if auto_text else ""),
                        "ok", dialog.id, {"scores": c.scores, "hits": c.hits})
        if not (cat == "spam" and behavior.get("crm_skip_spam", True)) or lead.crm_id:
            await outbox.enqueue(s, "crm_sync", {"dialog_id": dialog.id}, dedupe=True)
        if not (cat == "spam" and not behavior.get("notify_spam")):
            await outbox.enqueue(s, "tg_notify", {"dialog_id": dialog.id, "message_id": mid,
                                                  "card": first or became_complaint})
    outbox.kick()


# --- 3. Отправка в Авито -------------------------------------------------------------------------

@outbox.handler("avito_send")
async def avito_send(payload: dict) -> None:
    async with session_scope() as s:
        m = await s.get(Message, payload["message_id"])
        if m is None or m.status == "ok":
            return
        dialog = await s.get(Dialog, m.dialog_id)
        cfg = await store.integrations(s)
        chat_id, text = dialog.chat_id, m.text
    avito_id = await AvitoClient(cfg).send(chat_id, text)
    async with session_scope() as s:
        dialog = await _load(s, payload["dialog_id"])
        m = next(x for x in dialog.messages if x.id == payload["message_id"])
        m.status, m.avito_id = "ok", avito_id or m.avito_id
        dialog.last_text, dialog.last_at = m.text, utcnow()
        if dialog.first_reply_sec is None:
            first_in = next((x for x in dialog.messages if x.direction == "in"), None)
            if first_in:
                dialog.first_reply_sec = max(0, int((utcnow() - _aware(first_in.created_at)).total_seconds()))
        if m.author == "manager":
            dialog.unread = 0
            first_in = next((x for x in dialog.messages if x.direction == "in"), None)
            if dialog.manager_reply_sec is None and first_in:
                dialog.manager_reply_sec = max(0, int((utcnow() - _aware(first_in.created_at)).total_seconds()))
        who = {"bot": "Автоответ", "manager": "Ответ менеджера"}.get(m.author, "Сообщение")
        await log_event(s, "avito", f"{who} доставлен в чат Авито", "ok", dialog.id)
        if m.author == "manager" or dialog.lead and dialog.lead.crm_id:
            await outbox.enqueue(s, "crm_sync", {"dialog_id": dialog.id}, dedupe=True)


@outbox.on_fail("avito_send")
async def avito_send_failed(payload: dict, err: str) -> None:
    async with session_scope() as s:
        m = await s.get(Message, payload["message_id"])
        if m:
            m.status = "failed"


# --- 4. Битрикс24 -------------------------------------------------------------------------------

def _line(m: Message) -> str:
    who = {"client": "Клиент", "bot": "Автоответ", "manager": "Менеджер"}.get(m.author, m.author)
    via = {"telegram": " (из Telegram)", "admin": " (из LeadBridge)", "avito": ""}.get(m.via, "")
    return f"{who}{via}: {m.text}"


@outbox.handler("crm_sync")
async def crm_sync(payload: dict) -> None:
    async with session_scope() as s:
        dialog = await _load(s, payload["dialog_id"])
        lead = dialog.lead
        behavior = await store.get(s, "behavior")
        cfg = await store.integrations(s)
        if lead is None:
            return
        if lead.category == "spam" and behavior.get("crm_skip_spam", True) and not lead.crm_id:
            return
        msgs = [m for m in dialog.messages if m.id > lead.crm_msg_id and m.status != "failed"
                and not (m.direction == "out" and m.status == "pending")]
        snapshot = {
            "title": lead.title, "name": lead.name, "phone": lead.phone, "email": lead.email,
            "status": LEAD_STATUS_TO_B24.get(lead.status, "NEW"), "category": lead.category,
            "summary": dialog.summary, "draft": dialog.draft, "item": dialog.item_title,
            "price": dialog.item_price, "url": dialog.item_url, "chat": dialog.chat_id,
            "crm_id": lead.crm_id, "fields": dict(lead.crm_fields or {}),
            "lines": [_line(m) for m in msgs], "last_id": max([m.id for m in msgs], default=lead.crm_msg_id),
            "dialog_id": dialog.id,
        }
    b24 = Bitrix(cfg.get("bitrix_webhook", ""))
    e = html.escape
    cat_name = rules.CATEGORIES.get(snapshot["category"], "")
    if not snapshot["crm_id"]:
        comments = (f"<b>{e(cat_name)}</b>. {e(snapshot['summary'])}<br><br>"
                    + "<br>".join(e(x) for x in snapshot["lines"])
                    + (f"<br><br>Объявление: {e(snapshot['url'])}" if snapshot["url"] else "")
                    + f"<br>Чат Авито: {e(snapshot['chat'])}")
        fields = {
            "TITLE": snapshot["title"], "NAME": snapshot["name"] or "Покупатель Авито",
            "STATUS_ID": snapshot["status"], "OPENED": "Y", "SOURCE_ID": cfg.get("bitrix_source_id") or "OTHER",
            "SOURCE_DESCRIPTION": f"Авито, {cat_name.lower()}", "OPPORTUNITY": snapshot["price"] or 0,
            "CURRENCY_ID": "RUB", "COMMENTS": comments, "UTM_SOURCE": "avito", "UTM_MEDIUM": "messenger",
        }
        if snapshot["phone"]:
            fields["PHONE"] = [{"VALUE": snapshot["phone"], "VALUE_TYPE": "WORK"}]
        if snapshot["email"]:
            fields["EMAIL"] = [{"VALUE": snapshot["email"], "VALUE_TYPE": "WORK"}]
        crm_id = str(await b24.call("crm.lead.add", {"fields": fields, "params": {"REGISTER_SONET_EVENT": "Y"}}))
        sent = {"name": snapshot["name"], "phone": snapshot["phone"], "email": snapshot["email"],
                "status": snapshot["status"]}
        async with session_scope() as s:
            lead = await s.scalar(select(Lead).where(Lead.dialog_id == snapshot["dialog_id"]))
            lead.crm_id, lead.crm_url, lead.crm_error = crm_id, b24.lead_url(crm_id), ""
            lead.crm_msg_id, lead.crm_fields = snapshot["last_id"], sent
            await log_event(s, "bitrix", f"Создан лид #{crm_id} в {'эмуляторе ' if b24.emulated else ''}Битрикс24",
                            "ok", snapshot["dialog_id"], {"crm_id": crm_id})
        if behavior.get("bitrix_notify"):
            try:
                await b24.call("im.notify.system.add", {"USER_ID": b24.user_id, "MESSAGE":
                               f"Новая заявка с Авито: [URL={b24.lead_url(crm_id)}]{snapshot['title']}[/URL]"})
            except Exception:  # noqa: BLE001  уведомление необязательно
                pass
        return

    crm_id, old = snapshot["crm_id"], snapshot["fields"]
    upd: dict = {}
    if snapshot["name"] and snapshot["name"] != old.get("name"):
        upd["NAME"] = snapshot["name"]
    if snapshot["phone"] and snapshot["phone"] != old.get("phone"):
        upd["PHONE"] = [{"VALUE": snapshot["phone"], "VALUE_TYPE": "WORK"}]
    if snapshot["email"] and snapshot["email"] != old.get("email"):
        upd["EMAIL"] = [{"VALUE": snapshot["email"], "VALUE_TYPE": "WORK"}]
    if snapshot["status"] != old.get("status"):
        upd["STATUS_ID"] = snapshot["status"]
    if upd:
        upd["TITLE"] = snapshot["title"]
        await b24.call("crm.lead.update", {"id": crm_id, "fields": upd})
    if snapshot["lines"]:
        await b24.call("crm.timeline.comment.add", {"fields": {
            "ENTITY_ID": int(crm_id), "ENTITY_TYPE": "lead", "COMMENT": "\n".join(snapshot["lines"])}})
    async with session_scope() as s:
        lead = await s.scalar(select(Lead).where(Lead.dialog_id == snapshot["dialog_id"]))
        lead.crm_msg_id, lead.crm_error = snapshot["last_id"], ""
        lead.crm_fields = {**old, "name": snapshot["name"] or old.get("name", ""),
                           "phone": snapshot["phone"] or old.get("phone", ""),
                           "email": snapshot["email"] or old.get("email", ""), "status": snapshot["status"]}
        if upd or snapshot["lines"]:
            what = []
            if upd:
                what.append("обновлены поля " + ", ".join(k for k in upd if k != "TITLE"))
            if snapshot["lines"]:
                what.append(f"добавлено сообщений: {len(snapshot['lines'])}")
            await log_event(s, "bitrix", f"Лид #{crm_id}: " + "; ".join(what), "ok", snapshot["dialog_id"])


@outbox.on_fail("crm_sync")
async def crm_failed(payload: dict, err: str) -> None:
    async with session_scope() as s:
        lead = await s.scalar(select(Lead).where(Lead.dialog_id == payload["dialog_id"]))
        if lead:
            lead.crm_error = err[:1000]


# --- 5. Telegram ---------------------------------------------------------------------------------

def card_text(d: Dialog, lead: Lead | None, msg: Message, auto: Message | None) -> str:
    e = html.escape
    cat = d.category
    lines = [f"{CAT_EMOJI.get(cat, '🔵')} <b>{'Жалоба с Авито' if cat == 'complaint' else 'Новая заявка с Авито'}</b>"
             f" · {rules.CATEGORIES[cat]} ({int(d.confidence * 100)}%)"]
    if d.item_title:
        lines.append(f"<b>{e(d.item_title)}</b>" + (f" · {rules.rub(d.item_price)}" if d.item_price else ""))
    who = [f"👤 {e((lead.name if lead else '') or d.client_name or 'Покупатель')}"]
    if lead and lead.phone:
        who.append(f"📞 {e(lead.phone)}")
    lines.append(" · ".join(who))
    lines.append(f"💬 «{e(msg.text[:600])}»")
    lines += ["", f"🧠 <b>Сводка:</b> {e(d.summary)}"]
    if auto is not None:
        lines.append("🤖 Автоответ " + ("отправлен" if auto.status == "ok" else "отправляется"))
    if d.draft:
        lines += ["", "✍️ <b>Черновик ответа:</b>", f"<i>{e(d.draft)}</i>"]
    if lead and lead.crm_id:
        lines += ["", f"📋 Лид #{e(lead.crm_id)} в Битрикс24"]
    lines += ["", "↩️ Ответьте на это сообщение (Reply), чтобы написать клиенту в Авито."]
    return "\n".join(lines)


def follow_text(d: Dialog, lead: Lead | None, msg: Message) -> str:
    e = html.escape
    who = (lead.name if lead else "") or d.client_name or "Покупатель"
    t = f"💬 <b>{e(who)}</b>" + (f" · {e(d.item_title)}" if d.item_title else "") + f"\n{e(msg.text[:1500])}"
    if d.draft:
        t += f"\n\n✍️ <i>{e(d.draft)}</i>"
    return t + "\n\n↩️ Ответьте (Reply), чтобы написать клиенту."


def buttons(d: Dialog, lead: Lead | None, card: bool) -> list[list[dict]]:
    rows: list[list[dict]] = []
    if d.draft:
        rows.append([{"text": "✅ Отправить черновик", "callback_data": f"d:{d.id}"}])
    if card:
        rows.append([{"text": "🙋 Беру в работу", "callback_data": f"w:{d.id}"},
                     {"text": "🚫 Спам", "callback_data": f"s:{d.id}"}])
    links = []
    # Telegram принимает в кнопках только публичные https-ссылки
    if lead and lead.crm_url.startswith("https://"):
        links.append({"text": "📋 Лид в CRM", "url": lead.crm_url})
    if d.item_url.startswith("https://"):
        links.append({"text": "🔗 Объявление", "url": d.item_url})
    if links:
        rows.append(links)
    return rows


@outbox.handler("tg_notify")
async def tg_notify(payload: dict) -> None:
    async with session_scope() as s:
        d = await _load(s, payload["dialog_id"])
        msg = next((m for m in d.messages if m.id == payload["message_id"]), None)
        if msg is None:
            return
        auto = next((m for m in d.messages if m.author == "bot" and m.id > msg.id), None)
        text = card_text(d, d.lead, msg, auto) if payload.get("card") else follow_text(d, d.lead, msg)
        kb = buttons(d, d.lead, bool(payload.get("card")))
        cfg = await store.integrations(s)
        feed_id = payload.get("feed_id")
        if not feed_id:
            f = TgFeed(dialog_id=d.id, text=text, buttons=kb)
            s.add(f)
            await s.flush()
            feed_id = f.id
    # повтор после сбоя не создаёт вторую запись в ленте
    payload["feed_id"] = feed_id
    tg = Telegram(cfg.get("tg_bot_token", ""))
    targets = chat_ids(cfg.get("tg_chat_id", ""))
    if not (tg.enabled and targets):
        async with session_scope() as s:
            await log_event(s, "telegram", "Telegram не подключён: уведомление сохранено в ленте админки",
                            "info", payload["dialog_id"])
        return
    sent = []
    for chat in targets:
        if chat in payload.get("sent", []):
            continue
        mid = await tg.send(chat, text, kb)
        sent.append((chat, mid))
        payload.setdefault("sent", []).append(chat)
        async with session_scope() as s:
            s.add(TgLink(tg_chat_id=chat, tg_message_id=mid, dialog_id=payload["dialog_id"]))
    async with session_scope() as s:
        f = await s.get(TgFeed, feed_id)
        if f:
            f.delivered = True
        await log_event(s, "telegram", f"Уведомление отправлено в Telegram ({len(targets)} чат.)", "ok",
                        payload["dialog_id"])


# --- 6. Действия менеджера (Telegram, админка, лента) --------------------------------------------

async def manager_reply(dialog_id: int, text: str, via: str) -> int:
    text = text.strip()
    if not text:
        raise ValueError("Пустой ответ")
    async with session_scope() as s:
        d = await _load(s, dialog_id)
        m = Message(dialog_id=d.id, direction="out", author="manager", via=via, text=text[:4000], status="pending")
        s.add(m)
        if d.lead and d.lead.status in ("new", "spam"):
            d.lead.status = "work"
        d.unread = 0
        if via == "telegram":
            s.add(TgFeed(dialog_id=d.id, direction="in", text=text, delivered=True))
        await s.flush()
        await outbox.enqueue(s, "avito_send", {"message_id": m.id, "dialog_id": d.id})
        await log_event(s, via if via == "telegram" else "system",
                        f"Менеджер ответил ({'Telegram' if via == 'telegram' else 'LeadBridge'})", "info", d.id)
        mid = m.id
    outbox.kick()
    return mid


async def set_status(dialog_id: int, status: str) -> None:
    async with session_scope() as s:
        d = await _load(s, dialog_id)
        if d.lead is None:
            raise LookupError("У диалога нет заявки")
        d.lead.status = status
        if status == "spam":
            d.category, d.lead.category = "spam", "spam"
        elif d.category == "spam":
            d.category = d.lead.category = "question"
        if d.lead.crm_id or status != "spam":
            await outbox.enqueue(s, "crm_sync", {"dialog_id": d.id}, dedupe=True)
        await log_event(s, "system", f"Статус заявки: {status}", "info", d.id)
    outbox.kick()


async def set_category(dialog_id: int, category: str) -> None:
    if category not in rules.CATEGORIES:
        raise ValueError("Неизвестный тип")
    async with session_scope() as s:
        d = await _load(s, dialog_id)
        d.category, d.confidence = category, 1.0
        data = collected(d)
        templates = await store.get(s, "templates")
        behavior = await store.get(s, "behavior")
        wh = await store.get(s, "work_hours")
        tpl = templates.get(category) or {}
        d.draft = render(tpl.get("draft", ""), seed=d.chat_id, data=data, client_name=d.client_name,
                         item=d.item_title, price=d.item_price, work_hours=wh, behavior=behavior) if tpl.get("draft") else ""
        d.summary = rules.summary(category, data, d.client_name, d.item_title, d.last_text)
        if d.lead:
            d.lead.category = category
            if category == "spam":
                d.lead.status = "spam"
            elif d.lead.status == "spam":
                d.lead.status = "new"
        await outbox.enqueue(s, "crm_sync", {"dialog_id": d.id}, dedupe=True)
        await log_event(s, "system", f"Тип изменён вручную: {rules.CATEGORIES[category]}", "info", d.id)
    outbox.kick()


async def manager_action(dialog_id: int, action: str, via: str) -> str:
    """Кнопки карточки: d - отправить черновик, w - беру в работу, s - спам. Возвращает текст для всплывашки."""
    if action == "d":
        async with session_scope() as s:
            d = await s.get(Dialog, dialog_id)
            draft = d.draft if d else ""
        if not draft:
            return "Черновика нет"
        await manager_reply(dialog_id, draft, via)
        return "Черновик отправлен клиенту"
    if action == "w":
        await set_status(dialog_id, "work")
        return "Заявка взята в работу"
    if action == "s":
        await set_category(dialog_id, "spam")
        return "Помечено как спам"
    return "Неизвестное действие"


async def counts(s: AsyncSession) -> dict:
    unread = await s.scalar(select(func.count(Dialog.id)).where(Dialog.unread > 0, Dialog.category != "spam")) or 0
    new = await s.scalar(select(func.count(Lead.id)).where(Lead.status == "new")) or 0
    return {"unread": unread, "new_leads": new}


def public_url() -> str:
    return settings.base_url
