"""API админки: вход, сводка, диалоги, заявки, шаблоны и правила, подключения, журнал, очередь, лента Telegram."""
from __future__ import annotations

import csv
import io
from collections import Counter
from datetime import timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from ..config import settings
from ..db import session_scope
from ..emulator import avito as emu_avito
from ..emulator.bitrix import leads_view
from ..integrations.avito import AvitoClient, AvitoError
from ..integrations.bitrix import Bitrix, BitrixError, valid_webhook
from ..integrations.telegram import Telegram, TelegramError, chat_ids
from ..models import Dialog, Event, Lead, Message, Outbox, TgFeed, utcnow
from ..services import outbox, pipeline, rules, store
from ..services.events import log_event
from ..services.templates import PLACEHOLDERS, local_now, render
from .deps import Admin, check_password, make_token

auth_router = APIRouter(prefix="/api/auth", tags=["вход"])
router = APIRouter(prefix="/api/admin", tags=["админка"], dependencies=[Admin])
demo_router = APIRouter(prefix="/api/demo", tags=["демо"])


class LoginBody(BaseModel):
    login: str
    password: str


@auth_router.post("/login")
async def login(body: LoginBody):
    if not check_password(body.login, body.password):
        raise HTTPException(401, "Неверный логин или пароль")
    return {"token": make_token(body.login)}


# --- система и сводка -------------------------------------------------------------------------

def webhook_url() -> str:
    return f"{settings.base_url}/api/avito/webhook/{settings.get_webhook_secret()}"


@router.get("/system")
async def system():
    async with session_scope() as s:
        cfg = await store.integrations(s)
        c = await pipeline.counts(s)
        failed = await s.scalar(select(func.count(Outbox.id)).where(Outbox.status == "failed")) or 0
        pending = await s.scalar(select(func.count(Outbox.id)).where(Outbox.status == "pending")) or 0
    return {
        "avito": "emulator" if cfg.emulator else "real",
        "bitrix": "real" if cfg.get("bitrix_webhook") else "emulator",
        "telegram": "real" if cfg.get("tg_bot_token") and chat_ids(cfg.get("tg_chat_id")) else "feed",
        "badges": {**c, "failed": failed, "pending": pending},
        "company": settings.company_name, "demo_reset": settings.demo_reset,
    }


def _local(d):
    tz = ZoneInfo(settings.timezone)
    return (d if d.tzinfo else d.replace(tzinfo=ZoneInfo("UTC"))).astimezone(tz)


@router.get("/stats")
async def stats(days: int = Query(14, ge=1, le=90)):
    now = utcnow()
    since, prev_since = now - timedelta(days=days), now - timedelta(days=2 * days)
    async with session_scope() as s:
        dialogs = (await s.scalars(select(Dialog).where(Dialog.created_at >= prev_since)
                                   .options(selectinload(Dialog.lead)))).all()
        status_rows = (await s.execute(select(Lead.status, func.count(Lead.id)).group_by(Lead.status))).all()
        recent = (await s.scalars(select(Dialog).options(selectinload(Dialog.lead))
                                  .order_by(Dialog.last_at.desc()).limit(6))).all()
    cur = [d for d in dialogs if pipeline._aware(d.created_at) >= since]
    prev = [d for d in dialogs if pipeline._aware(d.created_at) < since]

    def kpi(ds):
        real = [d for d in ds if d.category != "spam"]
        replies = [d.first_reply_sec for d in real if d.first_reply_sec is not None]
        manual = [d.manager_reply_sec for d in real if d.manager_reply_sec is not None]
        return {"dialogs": len(ds), "leads": len(real), "spam": len(ds) - len(real),
                "auto": sum(1 for d in real if d.auto_replied),
                "crm": sum(1 for d in real if d.lead and d.lead.crm_id),
                "phones": sum(1 for d in real if d.lead and d.lead.phone),
                "reply_sec": round(sum(replies) / len(replies)) if replies else None,
                "manager_sec": round(sum(manual) / len(manual)) if manual else None}

    by_day: dict[str, Counter] = {}
    for i in range(days):
        day = (_local(now) - timedelta(days=days - 1 - i)).strftime("%Y-%m-%d")
        by_day[day] = Counter()
    hours = [0] * 24
    for d in cur:
        ld = _local(d.created_at)
        key = ld.strftime("%Y-%m-%d")
        if key in by_day:
            by_day[key][d.category] += 1
        hours[ld.hour] += 1
    cats = Counter(d.category for d in cur)
    return {
        "kpi": kpi(cur), "prev": kpi(prev),
        "by_day": [{"date": k, **{c: v.get(c, 0) for c in rules.CATEGORIES}} for k, v in by_day.items()],
        "by_category": [{"key": c, "label": n, "value": cats.get(c, 0)} for c, n in rules.CATEGORIES.items()],
        "by_hour": hours,
        "statuses": {st: n for st, n in status_rows},
        "recent": [_dialog_row(d) for d in recent],
    }


# --- диалоги ----------------------------------------------------------------------------------

def _dialog_row(d: Dialog) -> dict:
    lead = d.lead
    return {
        "id": d.id, "chat_id": d.chat_id, "client_name": (lead.name if lead and lead.name else d.client_name) or "Покупатель",
        "item_title": d.item_title, "item_price": d.item_price, "category": d.category, "confidence": d.confidence,
        "unread": d.unread, "last_text": d.last_text, "last_at": pipeline._aware(d.last_at).isoformat(),
        "created_at": pipeline._aware(d.created_at).isoformat(),
        "phone": lead.phone if lead else "", "status": lead.status if lead else "new",
        "crm_id": lead.crm_id if lead else "", "auto_replied": d.auto_replied,
    }


@router.get("/dialogs")
async def dialogs(category: str = "", q: str = "", unread: bool = False, limit: int = Query(100, le=500)):
    async with session_scope() as s:
        stmt = select(Dialog).options(selectinload(Dialog.lead)).order_by(Dialog.last_at.desc()).limit(limit)
        if category:
            stmt = stmt.where(Dialog.category == category)
        if unread:
            stmt = stmt.where(Dialog.unread > 0)
        if q.strip():
            like = f"%{q.strip()}%"
            stmt = stmt.outerjoin(Lead).where(or_(Dialog.client_name.ilike(like), Dialog.item_title.ilike(like),
                                                  Dialog.last_text.ilike(like), Lead.phone.ilike(like),
                                                  Lead.name.ilike(like)))
        rows = (await s.scalars(stmt)).all()
    return [_dialog_row(d) for d in rows]


def _msg(m: Message) -> dict:
    return {"id": m.id, "direction": m.direction, "author": m.author, "via": m.via, "text": m.text,
            "status": m.status, "created_at": pipeline._aware(m.created_at).isoformat()}


@router.get("/dialogs/{dialog_id}")
async def dialog(dialog_id: int):
    async with session_scope() as s:
        d = await s.scalar(select(Dialog).where(Dialog.id == dialog_id)
                           .options(selectinload(Dialog.messages), selectinload(Dialog.lead)))
        if d is None:
            raise HTTPException(404, "Диалог не найден")
        events = (await s.scalars(select(Event).where(Event.dialog_id == dialog_id).order_by(Event.id.desc())
                                  .limit(40))).all()
        d.unread = 0
        lead = d.lead
        data = pipeline.collected(d)
        return {
            **_dialog_row(d), "item_url": d.item_url, "draft": d.draft, "summary": d.summary,
            "messages": [_msg(m) for m in d.messages],
            "lead": None if lead is None else {
                "id": lead.id, "title": lead.title, "name": lead.name, "phone": lead.phone, "email": lead.email,
                "budget": lead.budget, "status": lead.status, "crm_id": lead.crm_id, "crm_url": lead.crm_url,
                "crm_error": lead.crm_error},
            "extracted": {"name": data.name, "phone": data.phone, "email": data.email, "budget": data.budget,
                          "delivery": data.delivery},
            "events": [_event(e) for e in events],
        }


class ReplyBody(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


@router.post("/dialogs/{dialog_id}/reply")
async def reply(dialog_id: int, body: ReplyBody):
    try:
        mid = await pipeline.manager_reply(dialog_id, body.text, "admin")
    except LookupError:
        raise HTTPException(404, "Диалог не найден") from None
    if not outbox.enabled():
        await outbox.run_pending()
    return {"ok": True, "message_id": mid}


class CategoryBody(BaseModel):
    category: str


@router.post("/dialogs/{dialog_id}/category")
async def change_category(dialog_id: int, body: CategoryBody):
    try:
        await pipeline.set_category(dialog_id, body.category)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    except LookupError:
        raise HTTPException(404, "Диалог не найден") from None
    return {"ok": True}


class StatusBody(BaseModel):
    status: str


@router.post("/dialogs/{dialog_id}/status")
async def change_status(dialog_id: int, body: StatusBody):
    if body.status not in pipeline.LEAD_STATUS_TO_B24:
        raise HTTPException(400, "Неизвестный статус")
    try:
        await pipeline.set_status(dialog_id, body.status)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from None
    return {"ok": True}


# --- заявки -----------------------------------------------------------------------------------

async def _leads(status: str = "", category: str = "") -> list[dict]:
    async with session_scope() as s:
        stmt = select(Lead).options(selectinload(Lead.dialog)).order_by(Lead.id.desc())
        if status:
            stmt = stmt.where(Lead.status == status)
        if category:
            stmt = stmt.where(Lead.category == category)
        rows = (await s.scalars(stmt)).all()
    return [{"id": r.id, "dialog_id": r.dialog_id, "title": r.title, "name": r.name, "phone": r.phone,
             "email": r.email, "budget": r.budget, "category": r.category, "status": r.status,
             "crm_id": r.crm_id, "crm_url": r.crm_url, "crm_error": r.crm_error,
             "item_title": r.dialog.item_title, "item_price": r.dialog.item_price,
             "created_at": pipeline._aware(r.created_at).isoformat()} for r in rows]


@router.get("/leads")
async def leads(status: str = "", category: str = ""):
    return await _leads(status, category)


@router.get("/leads.csv")
async def leads_csv():
    rows = await _leads()
    buf = io.StringIO()
    buf.write("\ufeff")
    w = csv.writer(buf, delimiter=";")
    w.writerow(["№", "Дата", "Тип", "Статус", "Имя", "Телефон", "E-mail", "Объявление", "Цена", "Бюджет", "Лид в CRM"])
    for r in rows:
        w.writerow([r["id"], r["created_at"][:16].replace("T", " "), rules.CATEGORIES.get(r["category"], ""),
                    r["status"], r["name"], r["phone"], r["email"], r["item_title"], r["item_price"] or "",
                    r["budget"] or "", r["crm_id"]])
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": 'attachment; filename="leadbridge-leads.csv"'})


# --- шаблоны, правила, песочница --------------------------------------------------------------

@router.get("/settings")
async def get_settings():
    async with session_scope() as s:
        return {"templates": await store.get(s, "templates"), "keywords": await store.get(s, "keywords"),
                "work_hours": await store.get(s, "work_hours"), "behavior": await store.get(s, "behavior"),
                "placeholders": PLACEHOLDERS, "categories": rules.CATEGORIES}


EDITABLE = ("templates", "keywords", "work_hours", "behavior")


@router.put("/settings/{key}")
async def put_settings(key: str, value: dict):
    if key not in EDITABLE:
        raise HTTPException(404, "Нет такой настройки")
    if key == "keywords":
        clean = {}
        for cat, words in value.items():
            if cat not in rules.CATEGORIES or not isinstance(words, dict):
                raise HTTPException(400, f"Неизвестный тип: {cat}")
            clean[cat] = {str(w).strip().lower(): max(1, min(10, int(v))) for w, v in words.items() if str(w).strip()}
        value = clean
    if key == "templates":
        for cat in value:
            if cat not in rules.CATEGORIES:
                raise HTTPException(400, f"Неизвестный тип: {cat}")
    async with session_scope() as s:
        if key in ("work_hours", "behavior"):
            value = {**(await store.get(s, key)), **value}
        await store.put(s, key, value)
        await log_event(s, "system", f"Изменены настройки: {key}")
    return {"ok": True}


class TestBody(BaseModel):
    text: str = Field(min_length=1, max_length=3000)
    client_name: str = ""
    item: str = "Шкаф-купе Кедр 180 см"
    price: int = 34900
    templates: dict | None = None   # несохранённые шаблоны - для предпросмотра в редакторе
    category: str = ""              # принудительный тип (предпросмотр шаблона конкретного типа)


@router.post("/rules/test")
async def rules_test(body: TestBody):
    """Песочница: как LeadBridge поймёт сообщение и что ответит - без отправки куда-либо."""
    async with session_scope() as s:
        keywords = await store.get(s, "keywords")
        templates = await store.get(s, "templates")
        behavior = await store.get(s, "behavior")
        wh = await store.get(s, "work_hours")
    if body.templates:
        templates = {**templates, **body.templates}
    c = rules.classify(body.text, keywords)
    if body.category in rules.CATEGORIES:
        c = rules.Classified(body.category, c.confidence, c.scores, c.hits)
    data = rules.extract(body.text)
    tpl = templates.get(c.category) or {}
    ctx = dict(seed=body.text, data=data, client_name=body.client_name, item=body.item, price=body.price,
               work_hours=wh, behavior=behavior)
    return {
        "category": c.category, "label": rules.CATEGORIES[c.category], "confidence": c.confidence,
        "scores": c.scores, "hits": c.hits,
        "extracted": {"name": data.name, "phone": data.phone, "email": data.email, "budget": data.budget,
                      "delivery": data.delivery},
        "summary": rules.summary(c.category, data, body.client_name, body.item, body.text),
        "auto": render(tpl["auto"], **ctx) if tpl.get("enabled") and tpl.get("auto") else "",
        "draft": render(tpl["draft"], **ctx) if tpl.get("draft") else "",
        "local_time": local_now().strftime("%H:%M"),
    }


# --- подключения ------------------------------------------------------------------------------

@router.get("/integrations")
async def get_integrations():
    async with session_scope() as s:
        cfg = await store.integrations(s)
    return {
        "avito_mode": cfg.avito_mode, "avito_client_id": cfg.get("avito_client_id", ""),
        "avito_user_id": str(cfg.get("avito_user_id", "")),
        "avito_client_secret": store.mask(cfg.get("avito_client_secret", "")),
        "bitrix_webhook": store.mask(cfg.get("bitrix_webhook", "")), "bitrix_source_id": cfg.get("bitrix_source_id"),
        "tg_bot_token": store.mask(cfg.get("tg_bot_token", "")), "tg_chat_id": cfg.get("tg_chat_id", ""),
        "webhook_url": webhook_url(), "public_url": settings.base_url,
        "emu_webhook_subscribed": bool(await emu_avito.webhook_url()),
    }


class IntegrationsBody(BaseModel):
    avito_mode: str | None = None
    avito_client_id: str | None = None
    avito_client_secret: str | None = None
    avito_user_id: str | None = None
    bitrix_webhook: str | None = None
    bitrix_source_id: str | None = None
    tg_bot_token: str | None = None
    tg_chat_id: str | None = None


@router.put("/integrations")
async def put_integrations(body: IntegrationsBody):
    data = body.model_dump(exclude_none=True)
    if "avito_mode" in data and data["avito_mode"] not in ("emulator", "real"):
        raise HTTPException(400, "Режим Авито: emulator или real")
    wh = (data.get("bitrix_webhook") or "").strip()
    if wh and "•••" not in wh and not valid_webhook(wh):
        raise HTTPException(400, "Вебхук Битрикс24 должен выглядеть так: https://портал.bitrix24.ru/rest/1/код/")
    async with session_scope() as s:
        saved = dict(await store.get(s, "integrations") or {})
        for k, v in data.items():
            v = str(v).strip()
            if k in store.SECRET_KEYS and "•••" in v:
                continue  # пришла маска - значение не меняли
            if k == "bitrix_webhook" and v:
                v = v.rstrip("/") + "/"
            saved[k] = v
        await store.put(s, "integrations", saved)
        await log_event(s, "system", "Изменены подключения: " + ", ".join(sorted(data)))
    return await get_integrations()


@router.post("/integrations/bitrix/check")
async def check_bitrix(create_source: bool = False):
    async with session_scope() as s:
        cfg = await store.integrations(s)
    b24 = Bitrix(cfg.get("bitrix_webhook", ""))
    try:
        info = await b24.check()
        if create_source and info["crm"]:
            code = await b24.ensure_source()
            async with session_scope() as s:
                saved = dict(await store.get(s, "integrations") or {})
                saved["bitrix_source_id"] = code
                await store.put(s, "integrations", saved)
            info["source"] = code
    except BitrixError as exc:
        return {"ok": False, "error": str(exc), "emulated": b24.emulated}
    ok = info["crm"]
    msg = (f"Подключено: {info['user']}. Права: {', '.join(info['scopes'])}" if ok
           else "У вебхука нет права crm - добавьте его в настройках вебхука")
    async with session_scope() as s:
        await log_event(s, "bitrix", f"Проверка подключения: {msg}", "ok" if ok else "warn")
    return {"ok": ok, "message": msg, **info}


@router.post("/integrations/telegram/check")
async def check_telegram():
    async with session_scope() as s:
        cfg = await store.integrations(s)
    tg = Telegram(cfg.get("tg_bot_token", ""))
    if not tg.enabled:
        return {"ok": False, "error": "Токен бота не указан"}
    try:
        me = await tg.me()
    except TelegramError as exc:
        return {"ok": False, "error": str(exc)}
    targets = chat_ids(cfg.get("tg_chat_id", ""))
    if not targets:
        return {"ok": False, "bot": me.get("username"),
                "error": f"Бот @{me.get('username')} найден. Напишите ему /start - он пришлёт ваш chat_id"}
    sent, errors = 0, []
    for chat in targets:
        try:
            await tg.send(chat, "✅ LeadBridge подключён. Сюда будут приходить заявки с Авито.")
            sent += 1
        except TelegramError as exc:
            errors.append(f"{chat}: {exc}")
    ok = sent == len(targets)
    return {"ok": ok, "bot": me.get("username"),
            "message": f"Бот @{me.get('username')}: тестовое сообщение отправлено ({sent} из {len(targets)})",
            "error": "; ".join(errors) + (" - сначала напишите боту /start" if errors else "")}


@router.post("/integrations/avito/check")
async def check_avito(subscribe: bool = False):
    async with session_scope() as s:
        cfg = await store.integrations(s)
    client = AvitoClient(cfg)
    try:
        me = await client.me()
        if subscribe:
            await client.subscribe(f"/api/avito/webhook/{settings.get_webhook_secret()}" if client.emulated
                                   else webhook_url())
    except AvitoError as exc:
        return {"ok": False, "error": str(exc), "emulated": client.emulated}
    msg = f"Аккаунт: {me.get('name')} (id {me.get('id')})" + (". Вебхук подписан" if subscribe else "")
    async with session_scope() as s:
        await log_event(s, "avito", f"Проверка подключения: {msg}", "ok")
    return {"ok": True, "message": msg, "emulated": client.emulated}


# --- журнал и очередь -------------------------------------------------------------------------

def _event(e: Event) -> dict:
    return {"id": e.id, "source": e.source, "level": e.level, "text": e.text, "dialog_id": e.dialog_id,
            "data": e.data, "created_at": pipeline._aware(e.created_at).isoformat()}


@router.get("/events")
async def events(source: str = "", level: str = "", limit: int = Query(200, le=1000)):
    async with session_scope() as s:
        stmt = select(Event).order_by(Event.id.desc()).limit(limit)
        if source:
            stmt = stmt.where(Event.source == source)
        if level:
            stmt = stmt.where(Event.level == level)
        rows = (await s.scalars(stmt)).all()
    return [_event(e) for e in rows]


@router.get("/outbox")
async def outbox_list(status: str = ""):
    async with session_scope() as s:
        stmt = select(Outbox).order_by(Outbox.id.desc()).limit(200)
        if status:
            stmt = stmt.where(Outbox.status == status)
        rows = (await s.scalars(stmt)).all()
    return [{"id": j.id, "kind": j.kind, "status": j.status, "attempts": j.attempts, "last_error": j.last_error,
             "dialog_id": j.payload.get("dialog_id"), "created_at": pipeline._aware(j.created_at).isoformat(),
             "next_at": pipeline._aware(j.next_at).isoformat()} for j in rows]


@router.post("/outbox/{job_id}/retry")
async def outbox_retry(job_id: int):
    if not await outbox.retry(job_id):
        raise HTTPException(404, "Задача не найдена или уже выполнена")
    if not outbox.enabled():
        await outbox.run_pending()
    return {"ok": True}


# --- лента Telegram и эмулятор CRM ------------------------------------------------------------

async def _feed(limit: int = 60) -> list[dict]:
    async with session_scope() as s:
        rows = (await s.scalars(select(TgFeed).order_by(TgFeed.id.desc()).limit(limit))).all()
    return [{"id": f.id, "dialog_id": f.dialog_id, "direction": f.direction, "text": f.text, "buttons": f.buttons,
             "delivered": f.delivered, "created_at": pipeline._aware(f.created_at).isoformat()} for f in reversed(rows)]


@router.get("/tg-feed")
async def tg_feed():
    return await _feed()


class FeedAction(BaseModel):
    dialog_id: int
    action: str = ""
    text: str = ""


async def _feed_action(body: FeedAction) -> dict:
    if body.text.strip():
        await pipeline.manager_reply(body.dialog_id, body.text, "telegram")
        result = "Отправлено клиенту"
    else:
        result = await pipeline.manager_action(body.dialog_id, body.action, "telegram")
    if not outbox.enabled():
        await outbox.run_pending()
    return {"ok": True, "result": result}


@router.post("/tg-feed/action")
async def tg_feed_action(body: FeedAction):
    return await _feed_action(body)


@router.get("/emu-bitrix/leads")
async def emu_bitrix_leads():
    return await leads_view()


@router.post("/demo/reset")
async def demo_reset():
    if not settings.demo_reset:
        raise HTTPException(403, "Сброс демо-данных выключен (DEMO_RESET=false)")
    from ..seed import reset_demo

    await reset_demo()
    return {"ok": True}


# --- публичное демо (только в режиме эмулятора: все данные выдуманные) ------------------------

@demo_router.get("/feed", dependencies=[Depends(emu_avito.emulator_on)])
async def demo_feed():
    return await _feed(40)


@demo_router.post("/feed/action", dependencies=[Depends(emu_avito.emulator_on)])
async def demo_feed_action(body: FeedAction):
    return await _feed_action(body)


@demo_router.get("/bitrix", dependencies=[Depends(emu_avito.emulator_on)])
async def demo_bitrix():
    async with session_scope() as s:
        cfg = await store.integrations(s)
    if cfg.get("bitrix_webhook"):
        return []  # подключён настоящий портал - его лиды смотрите в Битрикс24
    return await leads_view()
