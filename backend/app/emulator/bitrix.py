"""Эмулятор Битрикс24 (входящий вебхук). Нужен, когда портала нет или закончилось демо REST API.

Отвечает на те же методы и в том же формате {"result": ..., "time": {...}}, что и настоящий портал.
Лиды видны на странице /bitrix (канбан в стиле Битрикс24).
"""
from __future__ import annotations

import time

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select

from ..db import session_scope
from ..models import EmuBitrixLead, Setting, utcnow

router = APIRouter(prefix="/emulator/bitrix", tags=["эмулятор Битрикс24"], include_in_schema=False)
CODE = "demo-webhook"
SOURCES = [("CALL", "Звонок"), ("EMAIL", "Электронная почта"), ("WEB", "Веб-сайт"), ("ADVERTISING", "Реклама"),
           ("RECOMMENDATION", "По рекомендации"), ("WEBFORM", "CRM-форма"), ("OTHER", "Другое")]


def _ok(result, start: float):
    return {"result": result, "time": {"start": start, "finish": time.time(), "duration": time.time() - start}}


def _err(code: str, desc: str, status: int = 400):
    return JSONResponse({"error": code, "error_description": desc}, status_code=status)


def _now() -> str:
    return utcnow().astimezone().isoformat(timespec="seconds")


async def _sources(s) -> list[tuple[str, str]]:
    row = await s.get(Setting, "emu_bitrix_sources")
    return SOURCES + [tuple(x) for x in (row.value if row and row.value else [])]


@router.post("/rest/{uid}/{code}/{method}.json")
async def rest(uid: int, code: str, method: str, request: Request):
    start = time.time()
    if code != CODE:
        return _err("INVALID_CREDENTIALS", "Invalid request credentials", 401)
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        body = {}
    body = body or {}
    async with session_scope() as s:
        if method == "profile":
            return _ok({"ID": str(uid), "ADMIN": True, "NAME": "Мария", "LAST_NAME": "Менеджер",
                        "TIME_ZONE": "Europe/Moscow"}, start)
        if method == "scope":
            return _ok(["crm", "im", "user_brief"], start)
        if method == "crm.lead.fields":
            return _ok({k: {"type": "string", "title": k} for k in
                        ("TITLE", "NAME", "PHONE", "EMAIL", "STATUS_ID", "SOURCE_ID", "COMMENTS", "OPPORTUNITY")}, start)
        if method == "crm.lead.add":
            fields = dict(body.get("fields") or {})
            if not fields.get("TITLE"):
                return _err("", "Не заполнено обязательное поле «Название лида»")
            fields.setdefault("STATUS_ID", "NEW")
            fields["DATE_CREATE"] = fields["DATE_MODIFY"] = _now()
            lead = EmuBitrixLead(fields=fields, comments=[])
            s.add(lead)
            await s.flush()
            return _ok(lead.id, start)
        if method in ("crm.lead.update", "crm.lead.get"):
            lead = await s.get(EmuBitrixLead, int(body.get("id") or body.get("ID") or 0))
            if lead is None:
                return _err("", "Not found", 400)
            if method == "crm.lead.get":
                return _ok({"ID": str(lead.id), **lead.fields}, start)
            f = dict(lead.fields)
            for k, v in (body.get("fields") or {}).items():
                if k in ("PHONE", "EMAIL") and isinstance(v, list):
                    f[k] = (f.get(k) or []) + v  # как в Битрикс24: новое значение добавляется к старым
                else:
                    f[k] = v
            f["DATE_MODIFY"] = _now()
            lead.fields = f
            return _ok(True, start)
        if method == "crm.lead.list":
            rows = (await s.scalars(select(EmuBitrixLead).order_by(EmuBitrixLead.id.desc()).limit(50))).all()
            return _ok([{"ID": str(r.id), **{k: v for k, v in r.fields.items() if k != "COMMENTS"}} for r in rows], start)
        if method == "crm.timeline.comment.add":
            f = body.get("fields") or {}
            if str(f.get("ENTITY_TYPE", "")).lower() != "lead":
                return _err("", "Поддерживаются только лиды")
            lead = await s.get(EmuBitrixLead, int(f.get("ENTITY_ID") or 0))
            if lead is None:
                return _err("", "Element not found")
            lead.comments = [*lead.comments, {"id": len(lead.comments) + 1, "text": str(f.get("COMMENT", "")),
                                              "created": _now()}]
            return _ok(len(lead.comments), start)
        if method == "crm.status.list":
            return _ok([{"ENTITY_ID": "SOURCE", "STATUS_ID": c, "NAME": n} for c, n in await _sources(s)], start)
        if method == "crm.status.add":
            f = body.get("fields") or {}
            row = await s.get(Setting, "emu_bitrix_sources")
            extra = list(row.value) if row and row.value else []
            extra.append([f.get("STATUS_ID"), f.get("NAME")])
            if row:
                row.value = extra
            else:
                s.add(Setting(key="emu_bitrix_sources", value=extra))
            return _ok(len(SOURCES) + len(extra), start)
        if method == "im.notify.system.add":
            return _ok(int(time.time()), start)
    return _err("ERROR_METHOD_NOT_FOUND", "Method not found!", 404)


async def leads_view() -> list[dict]:
    async with session_scope() as s:
        rows = (await s.scalars(select(EmuBitrixLead).order_by(EmuBitrixLead.id.desc()))).all()
        sources = dict(await _sources(s))
    out = []
    for r in rows:
        f = r.fields
        out.append({"id": r.id, "title": f.get("TITLE", ""), "name": f.get("NAME", ""),
                    "phones": [p.get("VALUE") for p in f.get("PHONE") or []],
                    "status": f.get("STATUS_ID", "NEW"), "source": sources.get(f.get("SOURCE_ID", ""), f.get("SOURCE_ID", "")),
                    "source_description": f.get("SOURCE_DESCRIPTION", ""), "amount": f.get("OPPORTUNITY") or 0,
                    "comments_html": f.get("COMMENTS", ""), "created": f.get("DATE_CREATE"), "modified": f.get("DATE_MODIFY"),
                    "timeline": r.comments})
    return out
