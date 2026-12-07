"""Настройки в базе: шаблоны, ключевые слова, рабочие часы, подключения.

Значения из админки важнее значений из .env. Секреты (токены, вебхук) наружу отдаются только замаскированными.
"""
from __future__ import annotations

import copy
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..models import Setting
from .rules import DEFAULT_KEYWORDS
from .templates import DEFAULT_TEMPLATES

DEFAULTS: dict[str, Any] = {
    "templates": DEFAULT_TEMPLATES,
    "keywords": DEFAULT_KEYWORDS,
    "work_hours": {"enabled": True, "from": "09:00", "to": "20:00", "days": [1, 2, 3, 4, 5, 6]},
    "behavior": {
        "auto_reply": True,          # автоответ на первое сообщение
        "auto_reply_delay": 0,       # секунд до автоответа (чтобы выглядел «живым»)
        "crm_skip_spam": True,       # спам не попадает в CRM
        "notify_spam": False,        # спам не тревожит менеджера в Telegram
        "bitrix_notify": False,      # дублировать уведомление ответственному в Битрикс24 (im.notify)
        "manager_name": "Мария",
        "company_name": settings.company_name,
    },
    "integrations": {},
}

SECRET_KEYS = ("bitrix_webhook", "tg_bot_token", "avito_client_secret")


async def get(s: AsyncSession, key: str) -> Any:
    row = await s.get(Setting, key)
    default = copy.deepcopy(DEFAULTS.get(key))
    if row is None or row.value is None:
        return default
    if isinstance(default, dict) and isinstance(row.value, dict) and key not in ("templates", "keywords"):
        return {**default, **row.value}
    if key == "templates" and isinstance(row.value, dict):
        return {**default, **row.value}
    return row.value


async def put(s: AsyncSession, key: str, value: Any) -> None:
    row = await s.get(Setting, key)
    if row is None:
        s.add(Setting(key=key, value=value))
    else:
        row.value = value
    await s.flush()


class Integrations(dict):
    """Итоговые параметры подключений: из админки, иначе из .env."""

    @property
    def avito_mode(self) -> str:
        return self.get("avito_mode") or settings.avito_mode

    @property
    def emulator(self) -> bool:
        return self.avito_mode != "real"


# на время загрузки демо-данных: никаких запросов в настоящий портал и Telegram
FORCE_EMULATORS = False


async def integrations(s: AsyncSession) -> Integrations:
    if FORCE_EMULATORS:
        return Integrations(avito_mode="emulator", bitrix_webhook="", tg_bot_token="", tg_chat_id="",
                            bitrix_source_id="OTHER")
    saved = await get(s, "integrations") or {}
    keys = ("avito_mode", "avito_client_id", "avito_client_secret", "avito_user_id", "bitrix_webhook",
            "tg_bot_token", "tg_chat_id", "bitrix_source_id")
    out = Integrations()
    for k in keys:
        v = saved.get(k)
        out[k] = v if v not in (None, "") else getattr(settings, k, "")
    out["bitrix_source_id"] = out.get("bitrix_source_id") or "OTHER"
    return out


def mask(value: str) -> str:
    if not value:
        return ""
    if value.startswith("http"):
        # https://portal.bitrix24.ru/rest/1/abcd...wxyz/ -> код скрыт
        parts = value.rstrip("/").split("/")
        if len(parts) >= 2:
            parts[-1] = parts[-1][:2] + "•••" + parts[-1][-2:]
        return "/".join(parts) + "/"
    return value[:4] + "•••" + value[-3:] if len(value) > 9 else "•••"
