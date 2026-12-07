"""Шаблоны ответов «как от ИИ»: подстановка имени, товара, цены, приветствия по времени суток и
недостающих вопросов. Варианты шаблона разделяются строкой «---» и выбираются по номеру чата, чтобы
разные покупатели получали разные формулировки, а один покупатель - всегда одну.
"""
from __future__ import annotations

import re
import zlib
from datetime import datetime, time
from zoneinfo import ZoneInfo

from ..config import settings
from .rules import Extracted, rub

DEFAULT_TEMPLATES: dict[str, dict] = {
    "order": {
        "enabled": True,
        "auto": (
            "{greeting}{name_comma}! Спасибо, что выбрали «{item}». Товар в наличии, заявку уже передала "
            "менеджеру - он свяжется с вами, чтобы согласовать оплату и получение. {phone_line}{offhours_line}"
            "\n---\n"
            "{greeting}{name_comma}! Отличный выбор - «{item}» ещё доступен. Я зафиксировала заявку, менеджер "
            "скоро напишет и подскажет по оплате и доставке. {phone_line}{offhours_line}"
        ),
        "draft": (
            "{greeting}{name_comma}! Да, «{item}» в наличии, цена {price}. {delivery_line} "
            "Можем оформить сегодня: оплата при получении или переводом. {ask_line}"
        ),
    },
    "price": {
        "enabled": True,
        "auto": (
            "{greeting}{name_comma}! Цена «{item}» - {price}. Менеджер уже видит ваш вопрос и подскажет, "
            "какие сейчас есть скидки и акции. {phone_line}{offhours_line}"
            "\n---\n"
            "{greeting}{name_comma}! Сейчас «{item}» стоит {price}. Передала вопрос менеджеру - он посмотрит, "
            "что можно предложить по цене. {phone_line}{offhours_line}"
        ),
        "draft": (
            "{greeting}{name_comma}! Цена {price}.{budget_line} При покупке на этой неделе можем сделать "
            "скидку 5% и бесплатный подъём на этаж. Оформляем? {ask_line}"
        ),
    },
    "complaint": {
        "enabled": True,
        "auto": (
            "{greeting}{name_comma}. Нам очень жаль, что так вышло. Обращение передано старшему менеджеру "
            "с высоким приоритетом - он свяжется с вами в течение часа и решит вопрос. {phone_line}{offhours_line}"
        ),
        "draft": (
            "{name_comma_cap}приносим извинения за неудобства. Пришлите, пожалуйста, фото проблемы и дату "
            "покупки - заменим товар или вернём деньги в течение 3 рабочих дней. {ask_line}"
        ),
    },
    "question": {
        "enabled": True,
        "auto": (
            "{greeting}{name_comma}! Спасибо за вопрос по «{item}». Менеджер ответит в течение 15 минут "
            "и пришлёт подробности. {phone_line}{offhours_line}"
            "\n---\n"
            "{greeting}{name_comma}! Получили ваш вопрос про «{item}», уже уточняем детали - скоро вернёмся "
            "с ответом. {phone_line}{offhours_line}"
        ),
        "draft": (
            "{greeting}{name_comma}! По «{item}»: уточнила детали, пришлю фото и характеристики сюда в чат. "
            "Если удобнее голосом - {ask_line_lower}"
        ),
    },
    "spam": {"enabled": False, "auto": "", "draft": ""},
}

PLACEHOLDERS = {
    "greeting": "Приветствие по времени суток",
    "name_comma": "«, Анна», если имя известно",
    "item": "Название объявления",
    "price": "Цена из объявления",
    "phone_line": "Просьба оставить телефон или «Перезвоним на …»",
    "offhours_line": "Фраза про нерабочее время (только ночью и в выходные)",
    "delivery_line": "Про доставку или самовывоз",
    "budget_line": "Если бюджет клиента ниже цены",
    "ask_line": "Что уточнить у клиента",
    "company": "Название компании",
    "manager": "Имя менеджера",
}


def greeting(now: datetime) -> str:
    h = now.hour
    if 5 <= h < 12:
        return "Доброе утро"
    if 12 <= h < 18:
        return "Добрый день"
    if 18 <= h < 23:
        return "Добрый вечер"
    return "Здравствуйте"


def _hm(s: str) -> time:
    h, m = (s or "0:0").split(":")[:2]
    return time(int(h), int(m))


def is_work_time(now: datetime, wh: dict) -> bool:
    if not wh.get("enabled", True):
        return True
    if now.isoweekday() not in wh.get("days", [1, 2, 3, 4, 5]):
        return False
    t = now.time()
    return _hm(wh.get("from", "09:00")) <= t < _hm(wh.get("to", "20:00"))


def local_now() -> datetime:
    return datetime.now(ZoneInfo(settings.timezone))


def pick_variant(template: str, seed: str) -> str:
    variants = [v.strip() for v in re.split(r"\n\s*---\s*\n", template) if v.strip()]
    if not variants:
        return ""
    return variants[zlib.crc32(seed.encode()) % len(variants)]


def render(template: str, *, seed: str, data: Extracted, client_name: str, item: str, price: int,
           work_hours: dict, behavior: dict, now: datetime | None = None) -> str:
    now = now or local_now()
    name = data.name or (client_name.split()[0] if client_name.strip() else "")
    if name and not re.match(r"^[А-ЯЁA-Z][а-яёa-z]+$", name):
        name = ""  # «Мебель_Опт_2000» в профиле - не имя, обращаемся без него
    work = is_work_time(now, work_hours)
    phone_line = (f"Перезвоним на {data.phone}, как только освободится менеджер." if data.phone
                  else "Оставьте, пожалуйста, номер телефона - так будет быстрее.")
    if data.phone and work:
        phone_line = f"Перезвоним на {data.phone} в течение 15 минут."
    ask_line = ("Напишите, пожалуйста, номер телефона - согласуем удобное время." if not data.phone
                else f"Удобно, если перезвоню на {data.phone}?")
    values = {
        "greeting": greeting(now),
        "name_comma": f", {name}" if name else "",
        "name_comma_cap": f"{name}, " if name else "",
        "item": item or "товар",
        "price": rub(price) if price else "по запросу",
        "phone_line": phone_line,
        "offhours_line": "" if work else (
            f" Сейчас нерабочее время, менеджер ответит с {work_hours.get('from', '09:00')}."),
        "delivery_line": ("Доставим за 1-2 дня, стоимость посчитаем по адресу - напишите его, пожалуйста."
                          if data.delivery else "Забрать можно самовывозом, а можем и привезти."),
        "budget_line": (f" Ваш бюджет {rub(data.budget)} - можем предложить скидку или похожую модель дешевле."
                        if data.budget and price and data.budget < price else ""),
        "ask_line": ask_line,
        "ask_line_lower": ask_line[0].lower() + ask_line[1:],
        "company": behavior.get("company_name") or settings.company_name,
        "manager": behavior.get("manager_name") or "менеджер",
    }
    text = pick_variant(template, seed)

    def sub(m: re.Match) -> str:
        return str(values.get(m.group(1), m.group(0)))

    text = re.sub(r"\{(\w+)\}", sub, text)
    text = re.sub(r"[ \t]{2,}", " ", text).replace(" .", ".").strip()
    return text
