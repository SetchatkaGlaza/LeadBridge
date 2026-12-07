"""Демо-данные: объявления мебельной мастерской и ~40 диалогов за две недели.

Диалоги не вставляются в таблицы напрямую, а проходят весь настоящий путь: эмулятор Авито -> вебхук ->
разбор -> автоответ -> лид в эмуляторе Битрикс24 -> лента Telegram. Потом время сдвигается в прошлое,
чтобы на графиках была история. В настоящий портал и Telegram при этом ничего не уходит.
"""
from __future__ import annotations

import logging
import random
from datetime import timedelta

from sqlalchemy import delete, select

from .config import settings
from .db import session_scope
from .emulator import avito as emu
from .models import (Dialog, EmuBitrixLead, EmuChat, EmuItem, EmuMessage, Event, Lead, Message, Outbox, Setting,
                     TgFeed, TgLink, utcnow)
from .services import outbox, pipeline, store

log = logging.getLogger("leadbridge.seed")

ITEMS = [
    ("Шкаф-купе Кедр 180 см, зеркальный", 34900, "wardrobe"),
    ("Кухонный гарнитур Прованс 2,4 м", 89000, "kitchen"),
    ("Обеденный стол из массива дуба 160×90", 24500, "table"),
    ("Комод Сканди, 4 ящика, белый", 12900, "dresser"),
    ("Кровать с подъёмным механизмом 160×200", 31500, "bed"),
    ("Детская двухъярусная кровать Лесная", 27800, "bunk"),
]
SHORT = ["Шкаф", "Гарнитур", "Стол", "Комод", "Кровать", "Кровать"]
NAMES = ["Анна", "Сергей", "Ольга", "Дмитрий", "Екатерина", "Игорь", "Наталья", "Алексей", "Марина", "Павел",
         "Юлия", "Андрей", "Светлана", "Максим", "Татьяна", "Роман", "Елена", "Виктор", "Ирина", "Николай"]

POOLS = {
    "order": [
        "Здравствуйте! {item_short} ещё актуален? Хочу купить. Меня зовут {name}, телефон {phone}",
        "Добрый день, беру. Можно доставку в Череповец? Я {name}, {phone}",
        "Отложите, пожалуйста, до субботы - заберу сам. {phone}",
        "Хочу заказать, как оформить? Нужна доставка на 5 этаж",
        "Готов купить сегодня, когда можно забрать? Это {name}",
        "Здравствуйте, хочу купить, есть доставка по Вологде? Мой номер {phone}",
    ],
    "price": [
        "Какая последняя цена?",
        "Здравствуйте, торг уместен? Готов взять за {budget} тыс",
        "Сколько стоит с доставкой до Сокола?",
        "Скидку сделаете? Бюджет до {budget} тыс. Это {name}",
        "Добрый вечер, почему так дорого? Уступите немного?",
    ],
    "question": [
        "Подскажите, из какого материала? И какие размеры?",
        "А другой цвет есть?",
        "Какая гарантия и сколько времени изготовление?",
        "Есть ли фото в интерьере? Хочу посмотреть вживую, где можно?",
        "Можно ли сделать на 20 см уже?",
    ],
    "complaint": [
        "Купил у вас на прошлой неделе - пришёл с трещиной на фасаде! Верните деньги или замените",
        "Доставка опоздала на два дня, никто не позвонил. Очень недовольна",
        "Ящик сломался через неделю, это брак. Жду решения, иначе претензия",
    ],
    "spam": [
        "Заработок от 5000 в день без вложений! Переходи t.me/dohod_bez_vlozheniy",
        "Продвижение объявлений на Авито, подписчики и просмотры. Пишите в whatsapp",
        "Служба безопасности Авито: подтвердите аккаунт по ссылке http://avito-check.example",
    ],
}
FOLLOW = {
    "order": ["Адрес: Вологда, ул. Ленинградская, 71. Удобно после 18:00", "Хорошо, жду звонка",
              "Оплата картой при получении можно?"],
    "price": ["Ок, тогда беру. Мой номер {phone}", "Дороговато, подумаю", "Давайте за {budget} и договорились"],
    "question": ["Спасибо! А доставка сколько стоит?", "Понял, тогда хочу заказать. {phone}"],
    "complaint": ["Фото отправил. Телефон {phone}", "Хорошо, жду звонка"],
}
MANAGER = {
    "order": ["Записала! Привезём в четверг с 18 до 21, перед выездом позвоним.",
              "Отлично, оформила заказ. Доставка 1500 ₽, подъём бесплатно."],
    "price": ["Можем сделать скидку 7%, итоговая цена в чате выше. Оформляем?",
              "К сожалению, ниже уже не можем, но доставка в подарок."],
    "question": ["Каркас ЛДСП Egger 16 мм, фасады МДФ. Размеры 180×60×240. Пришлю фото.",
                 "Да, делаем под размер, срок 10 рабочих дней, гарантия 2 года."],
    "complaint": ["Приносим извинения! Замену фасада привезём бесплатно в пятницу.",
                  "Простите за ситуацию, оформили возврат, деньги придут в течение 3 дней."],
}


def _phone(r: random.Random) -> str:
    fmt = r.choice(["+7 9{a} {b}-{c}-{d}", "89{a}{b}{c}{d}", "8 (9{a}) {b}-{c}-{d}"])
    return fmt.format(a=r.randint(10, 99), b=r.randint(100, 999), c=r.randint(10, 99), d=r.randint(10, 99))


def script(r: random.Random, idx: int) -> dict:
    cat = r.choices(["order", "price", "question", "complaint", "spam"], weights=[34, 24, 22, 8, 12])[0]
    name = r.choice(NAMES)
    item_i = r.randrange(len(ITEMS))
    title, price, _ = ITEMS[item_i]
    budget = max(5, int(price * r.uniform(0.75, 0.92) / 1000))
    fill = dict(name=name, phone=_phone(r), budget=budget, item_short=SHORT[item_i])
    msgs = [("c", r.choice(POOLS[cat]).format(**fill))]
    status = "new"
    if cat != "spam" and r.random() < 0.8:
        msgs.append(("m", r.choice(MANAGER[cat])))
        status = "work"
        if r.random() < 0.6 and cat in FOLLOW:
            msgs.append(("c", r.choice(FOLLOW[cat]).format(**fill)))
        status = r.choices(["work", "won", "lost"], weights=[3, 5, 2])[0]
    buyer = "Продвижение 24" if cat == "spam" else name
    return {"cat": cat, "buyer": buyer, "item": item_i, "msgs": msgs, "status": status}


async def _clear() -> None:
    async with session_scope() as s:
        for model in (TgLink, TgFeed, Outbox, Event, Message, Lead, Dialog, EmuMessage, EmuChat, EmuItem, EmuBitrixLead):
            await s.execute(delete(model))
        await s.execute(delete(Setting).where(Setting.key.in_(["emu_webhook_url", "emu_bitrix_sources"])))


async def _shift(dialog_id: int, base, step_minutes: list[float]) -> None:
    """Сдвинуть время диалога в прошлое: base - первое сообщение, дальше паузы между сообщениями."""
    async with session_scope() as s:
        d = await s.get(Dialog, dialog_id)
        msgs = (await s.scalars(select(Message).where(Message.dialog_id == dialog_id).order_by(Message.id))).all()
        t = base
        times = []
        for i, m in enumerate(msgs):
            if i:
                gap = 0.08 if m.author == "bot" else step_minutes[min(i, len(step_minutes) - 1)]
                t = t + timedelta(minutes=gap)
            m.created_at = t
            times.append(t)
        d.created_at, d.last_at = base, times[-1] if times else base
        bot = next((m for m in msgs if m.author == "bot"), None)
        mgr = next((m for m in msgs if m.direction == "out"), None)
        man = next((m for m in msgs if m.author == "manager"), None)
        if mgr is not None:
            d.first_reply_sec = int((mgr.created_at - base).total_seconds())
        if man is not None:
            d.manager_reply_sec = int((man.created_at - base).total_seconds())
        if bot is not None:
            d.first_reply_sec = 5
        lead = await s.scalar(select(Lead).where(Lead.dialog_id == dialog_id))
        if lead:
            lead.created_at = base + timedelta(seconds=3)
        for model in (Event, TgFeed):
            rows = (await s.scalars(select(model).where(model.dialog_id == dialog_id).order_by(model.id))).all()
            for k, row in enumerate(rows):
                row.created_at = base + timedelta(seconds=2 + k * 20)
        chat = await s.get(EmuChat, d.chat_id)
        if chat:
            chat.created_at = base
            chat.updated_at = times[-1] if times else base
            emsgs = (await s.scalars(select(EmuMessage).where(EmuMessage.chat_id == chat.id)
                                     .order_by(EmuMessage.created_at))).all()
            for m, tt in zip(emsgs, times):
                m.created_at = tt
        if lead and lead.crm_id and lead.crm_url.startswith(settings.base_url):
            bl = await s.get(EmuBitrixLead, int(lead.crm_id))
            if bl:
                iso = base.astimezone().isoformat(timespec="seconds")
                bl.fields = {**bl.fields, "DATE_CREATE": iso}
                bl.created_at = base


async def _buyer_says(chat_id: str, text: str) -> None:
    await emu.buyer_send(chat_id, emu.BuyerMsg(text=text))
    await outbox.run_pending()


async def seed(n_dialogs: int = 38, fresh: int = 3) -> None:
    store.FORCE_EMULATORS = True
    # история генерируется «сейчас», а время сообщений сдвигается задним числом:
    # приписка «сейчас нерабочее время» в старых диалогах выглядела бы нелепо
    async with session_scope() as s:
        wh = await store.get(s, "work_hours")
        await store.put(s, "work_hours", {**wh, "enabled": False})
    try:
        await _seed(n_dialogs, fresh)
    finally:
        store.FORCE_EMULATORS = False
        async with session_scope() as s:
            await store.put(s, "work_hours", wh)


async def _seed(n_dialogs: int, fresh: int) -> None:
    r = random.Random(20261130)
    async with session_scope() as s:
        for i, (title, price, img) in enumerate(ITEMS):
            s.add(EmuItem(id=i + 1, title=title, price=price, image=img))
        await store.put(s, "emu_webhook_url", f"/api/avito/webhook/{settings.get_webhook_secret()}")
    now = utcnow()
    for idx in range(n_dialogs):
        sc = script(r, idx)
        is_fresh = idx >= n_dialogs - fresh
        if is_fresh:
            sc = [
                {"cat": "order", "buyer": "Анна", "item": 0, "status": "new", "msgs": [("c", emu.SCENARIOS[0]["text"])]},
                {"cat": "price", "buyer": "Дмитрий", "item": 2, "status": "new", "msgs": [("c", emu.SCENARIOS[1]["text"])]},
                {"cat": "question", "buyer": "Ольга", "item": 1, "status": "new",
                 "msgs": [("c", emu.SCENARIOS[2]["text"])]},
            ][idx - (n_dialogs - fresh)]
        chat = await emu.new_chat(emu.NewChat(item_id=sc["item"] + 1, buyer_name=sc["buyer"]))
        for role, text in sc["msgs"]:
            if role == "c":
                await _buyer_says(chat["id"], text)
            else:
                async with session_scope() as s:
                    did = await s.scalar(select(Dialog.id).where(Dialog.chat_id == chat["id"]))
                await pipeline.manager_reply(did, text, r.choice(["telegram", "telegram", "admin"]))
                await outbox.run_pending()
        async with session_scope() as s:
            d = await s.scalar(select(Dialog).where(Dialog.chat_id == chat["id"]))
            did = d.id
            lead = await s.scalar(select(Lead).where(Lead.dialog_id == did))
            if lead and sc["status"] in ("won", "lost") and lead.status != "spam":
                lead.status = sc["status"]
                await outbox.enqueue(s, "crm_sync", {"dialog_id": did}, dedupe=True)
            if not is_fresh:
                d.unread = 0
        await outbox.run_pending()
        if is_fresh:
            k = idx - (n_dialogs - fresh)
            base = now - timedelta(minutes=[38, 21, 6][k])
        else:
            days = int(r.triangular(0, 13.9, 2))
            hour = r.choices(range(24), weights=[0, 0, 0, 0, 0, 0, 1, 2, 4, 6, 8, 8, 7, 7, 7, 6, 6, 6, 7, 8, 8, 6, 3, 1])[0]
            local = (now - timedelta(days=days)).astimezone()
            base = local.replace(hour=hour, minute=r.randint(0, 59), second=r.randint(0, 59))
            if base > now - timedelta(hours=1):
                base -= timedelta(days=1)
        await _shift(did, base, [0, r.uniform(2, 25), r.uniform(1, 12), r.uniform(1, 30)])
    async with session_scope() as s:
        await s.execute(delete(Event).where(Event.dialog_id.is_(None)))
    log.info("Демо-данные загружены: %s диалогов", n_dialogs)


async def reset_demo() -> None:
    await _clear()
    await seed()
