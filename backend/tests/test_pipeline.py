"""Весь путь заявки: вебхук Авито -> разбор -> автоответ -> Битрикс24 -> Telegram -> ответ менеджера."""
import httpx
from sqlalchemy import select

from app.db import session_scope
from app.integrations import http
from app.models import Dialog, EmuBitrixLead, EmuMessage, Lead, Message, Outbox, TgFeed, TgLink
from app.services import outbox, tgbot
from app.services.outbox import run_pending

from .conftest import HOOK, Recorder, buyer, fake_telegram, set_behavior, set_integrations

ORDER = "Здравствуйте! Шкаф ещё актуален? Хочу купить, нужна доставка. Меня зовут Анна, +7 921 123-45-67"


async def _dialog(chat_id: str) -> Dialog:
    async with session_scope() as s:
        d = await s.scalar(select(Dialog).where(Dialog.chat_id == chat_id))
        d.messages_ = (await s.scalars(select(Message).where(Message.dialog_id == d.id).order_by(Message.id))).all()
        d.lead_ = await s.scalar(select(Lead).where(Lead.dialog_id == d.id))
        return d


async def _emu_messages(chat_id: str) -> list[EmuMessage]:
    async with session_scope() as s:
        return (await s.scalars(select(EmuMessage).where(EmuMessage.chat_id == chat_id)
                                .order_by(EmuMessage.created_at))).all()


async def test_webhook_requires_secret(client):
    r = await client.post("/api/avito/webhook/wrong", json={})
    assert r.status_code == 404


async def test_full_flow_in_emulators(client):
    chat = await buyer(client, ORDER)
    d = await _dialog(chat)
    assert d.category == "order" and d.confidence > 0.7
    assert d.item_title.startswith("Шкаф-купе") and d.item_price == 34900 and d.client_name == "Анна"
    assert [m.author for m in d.messages_] == ["client", "bot"]
    assert d.messages_[1].status == "ok" and d.messages_[1].avito_id
    assert d.first_reply_sec is not None
    # автоответ виден покупателю в эмуляторе Авито
    emu = await _emu_messages(chat)
    assert len(emu) == 2 and emu[1].author_id == "100500" and "Анна" in emu[1].text
    # лид в эмуляторе Битрикс24 со всеми полями
    lead = d.lead_
    assert lead.phone == "+7 (921) 123-45-67" and lead.crm_id and lead.status == "new"
    async with session_scope() as s:
        bl = await s.get(EmuBitrixLead, int(lead.crm_id))
    f = bl.fields
    assert f["TITLE"].startswith("Авито: Шкаф-купе") and f["NAME"] == "Анна" and f["STATUS_ID"] == "NEW"
    assert f["PHONE"] == [{"VALUE": "+7 (921) 123-45-67", "VALUE_TYPE": "WORK"}]
    assert f["UTM_SOURCE"] == "avito" and f["OPPORTUNITY"] == 34900 and "Заказ" in f["COMMENTS"]
    # без токена Telegram карточка сохраняется в ленте админки
    async with session_scope() as s:
        feed = (await s.scalars(select(TgFeed))).all()
    assert len(feed) == 1 and "Новая заявка с Авито" in feed[0].text and "Сводка" in feed[0].text
    assert feed[0].buttons[0][0]["callback_data"] == f"d:{d.id}"


async def test_duplicates_system_and_echo_are_ignored(client):
    chat = await buyer(client, ORDER)
    emu = await _emu_messages(chat)
    base = {"id": "x", "version": "v3.0.0", "timestamp": 1, "payload": {"type": "message", "value": {
        "id": emu[0].id, "chat_id": chat, "user_id": 100500, "author_id": int(emu[0].author_id),
        "created": 1, "type": "text", "content": {"text": emu[0].text}}}}
    assert (await client.post(HOOK, json=base)).json()["result"] == "ignored:duplicate"
    base["payload"]["value"].update(id="sys-1", author_id=0, content={"text": "Покупатель смотрит контакты"})
    assert (await client.post(HOOK, json=base)).json()["result"] == "ignored:system"
    # эхо нашего же автоответа
    base["payload"]["value"].update(id="echo-1", author_id=100500, content={"text": emu[1].text})
    assert (await client.post(HOOK, json=base)).json()["result"] in ("ignored:echo", "ignored:duplicate")
    # продавец ответил прямо из приложения Авито - сохраняем как ответ менеджера
    base["payload"]["value"].update(id="own-1", content={"text": "Позвоню через 5 минут"})
    assert (await client.post(HOOK, json=base)).json()["result"] == "stored:own"
    base["payload"]["type"] = "status"
    assert (await client.post(HOOK, json=base)).json()["result"] == "ignored:type"
    d = await _dialog(chat)
    assert [m.author for m in d.messages_] == ["client", "bot", "manager"]


async def test_followup_updates_lead_and_timeline(client):
    chat = await buyer(client, "Подскажите, какие размеры?", name="Ольга")
    d = await _dialog(chat)
    assert d.category == "question" and not d.lead_.phone
    await buyer(client, "Спасибо, тогда беру! Мой номер 89115556677", chat_id=chat)
    d = await _dialog(chat)
    assert d.category == "order"                      # вопрос перерос в заказ
    assert [m.author for m in d.messages_] == ["client", "bot", "client"]  # второй автоответ не нужен
    async with session_scope() as s:
        bl = await s.get(EmuBitrixLead, int(d.lead_.crm_id))
    assert bl.fields["PHONE"][-1]["VALUE"] == "+7 (911) 555-66-77"
    assert "Клиент: Спасибо, тогда беру" in bl.comments[-1]["text"]


async def test_complaint_later_gets_its_own_auto_reply(client):
    chat = await buyer(client, "Какие размеры у шкафа?", name="Игорь")
    await buyer(client, "Купил у вас комод, пришёл с трещиной! Верните деньги", chat_id=chat)
    d = await _dialog(chat)
    assert d.category == "complaint"
    bots = [m.text for m in d.messages_ if m.author == "bot"]
    assert len(bots) == 2 and "очень жаль" in bots[1]


async def test_spam_skips_crm_and_manager(client):
    chat = await buyer(client, "Заработок без вложений! Переходи t.me/dohod", name="Продвижение")
    d = await _dialog(chat)
    assert d.category == "spam" and d.lead_.status == "spam" and not d.lead_.crm_id
    assert [m.author for m in d.messages_] == ["client"]
    async with session_scope() as s:
        assert not (await s.scalars(select(EmuBitrixLead))).all()
        assert not (await s.scalars(select(TgFeed))).all()


async def test_manager_reply_from_admin(admin):
    chat = await buyer(admin, ORDER)
    d = await _dialog(chat)
    r = await admin.post(f"/api/admin/dialogs/{d.id}/reply", json={"text": "Привезём в четверг"})
    assert r.status_code == 200
    await run_pending()
    emu = await _emu_messages(chat)
    assert emu[-1].text == "Привезём в четверг" and emu[-1].author_id == "100500"
    d = await _dialog(chat)
    assert d.lead_.status == "work" and d.manager_reply_sec is not None
    async with session_scope() as s:
        bl = await s.get(EmuBitrixLead, int(d.lead_.crm_id))
    assert bl.fields["STATUS_ID"] == "IN_PROCESS"
    assert "Менеджер (из LeadBridge): Привезём в четверг" in bl.comments[-1]["text"]


async def test_bitrix_outage_is_retried(client):
    """Портал недоступен: заявка не теряется, задача повторяется, ошибка видна в админке."""
    state = {"fail": True}
    portal = Recorder(lambda req, body: httpx.Response(503, text="Service Unavailable") if state["fail"]
                      else httpx.Response(200, json={"result": 77}))
    http.overrides["bitrix"] = httpx.MockTransport(portal)
    await set_integrations(bitrix_webhook="https://demo.bitrix24.ru/rest/1/abc123/")
    chat = await buyer(client, ORDER)
    async with session_scope() as s:
        job = await s.scalar(select(Outbox).where(Outbox.kind == "crm_sync"))
        assert job.status == "pending" and job.attempts == 1 and "HTTP_503" in job.last_error
        job.next_at = job.created_at  # «прошло время»
    state["fail"] = False
    await run_pending()
    d = await _dialog(chat)
    assert d.lead_.crm_id == "77" and d.lead_.crm_url == "https://demo.bitrix24.ru/crm/lead/details/77/"
    url, body = portal.calls[-1]
    assert url == "https://demo.bitrix24.ru/rest/1/abc123/crm.lead.add.json"
    assert body["fields"]["PHONE"][0]["VALUE"] == "+7 (921) 123-45-67"


async def test_bitrix_auth_error_fails_without_retry(admin):
    portal = Recorder(lambda req, body: httpx.Response(401, json={"error": "INVALID_CREDENTIALS",
                                                                "error_description": "Invalid request credentials"}))
    http.overrides["bitrix"] = httpx.MockTransport(portal)
    await set_integrations(bitrix_webhook="https://demo.bitrix24.ru/rest/1/bad/")
    chat = await buyer(admin, ORDER)
    d = await _dialog(chat)
    assert "INVALID_CREDENTIALS" in d.lead_.crm_error
    jobs = (await admin.get("/api/admin/outbox?status=failed")).json()
    assert len(jobs) == 1 and jobs[0]["kind"] == "crm_sync"
    # починили вебхук и нажали «Повторить»
    http.overrides["bitrix"] = httpx.MockTransport(lambda req: httpx.Response(200, json={"result": 5}))
    assert (await admin.post(f"/api/admin/outbox/{jobs[0]['id']}/retry")).status_code == 200
    d = await _dialog(chat)
    assert d.lead_.crm_id == "5"


async def test_telegram_card_reply_and_buttons(client):
    tg = fake_telegram()
    await set_integrations(tg_bot_token="123:abc", tg_chat_id="555")
    chat = await buyer(client, ORDER)
    d = await _dialog(chat)
    url, body = tg.calls[-1]
    assert url.endswith("/bot123:abc/sendMessage") and body["chat_id"] == "555" and body["parse_mode"] == "HTML"
    assert "Анна" in body["text"] and "+7 (921) 123-45-67" in body["text"]
    kb = body["reply_markup"]["inline_keyboard"]
    assert kb[0][0]["callback_data"] == f"d:{d.id}" and kb[1][1]["callback_data"] == f"s:{d.id}"
    async with session_scope() as s:
        link = await s.scalar(select(TgLink))
    assert link.tg_chat_id == "555" and link.dialog_id == d.id

    # менеджер отвечает на карточку через Reply
    upd = {"update_id": 1, "message": {"message_id": 900, "chat": {"id": 555}, "text": "Добрый день! Привезём завтра",
                                       "reply_to_message": {"message_id": link.tg_message_id}}}
    assert await tgbot.handle_update(upd) == "reply"
    await run_pending()
    emu = await _emu_messages(chat)
    assert emu[-1].text == "Добрый день! Привезём завтра"

    # кнопка «Отправить черновик»
    cb = {"update_id": 2, "callback_query": {"id": "cb1", "data": f"d:{d.id}",
                                             "message": {"message_id": link.tg_message_id, "chat": {"id": 555}}}}
    assert await tgbot.handle_update(cb) == "action:d"
    await run_pending()
    emu = await _emu_messages(chat)
    assert emu[-1].text == d.draft
    assert "answerCallbackQuery" in tg.methods() and "editMessageReplyMarkup" in tg.methods()
    d = await _dialog(chat)
    assert [m.via for m in d.messages_ if m.author == "manager"] == ["telegram", "telegram"]


async def test_telegram_access_and_start(client):
    tg = fake_telegram()
    await set_integrations(tg_bot_token="123:abc", tg_chat_id="555")
    assert await tgbot.handle_update({"update_id": 1, "message": {"message_id": 1, "chat": {"id": 777},
                                                                  "text": "/start"}}) == "start"
    assert "777" in tg.calls[-1][1]["text"]          # незнакомцу бот подсказывает его chat_id
    assert await tgbot.handle_update({"update_id": 2, "message": {"message_id": 2, "chat": {"id": 777},
                                                                  "text": "привет"}}) == "denied"
    cb = {"update_id": 3, "callback_query": {"id": "x", "data": "s:1", "message": {"message_id": 1, "chat": {"id": 777}}}}
    assert await tgbot.handle_update(cb) == "denied"
    assert await tgbot.handle_update({"update_id": 4, "message": {"message_id": 3, "chat": {"id": 555},
                                                                  "text": "/stats"}}) == "stats"
    assert "За 24 часа" in tg.calls[-1][1]["text"]
    assert await tgbot.handle_update({"update_id": 5, "message": {"message_id": 4, "chat": {"id": 555},
                                                                  "text": "просто текст"}}) == "no-reply"


async def test_spam_button_from_feed(admin):
    chat = await buyer(admin, "Какая цена?", name="Пётр")
    d = await _dialog(chat)
    r = await admin.post("/api/admin/tg-feed/action", json={"dialog_id": d.id, "action": "s"})
    assert r.json()["result"] == "Помечено как спам"
    d = await _dialog(chat)
    async with session_scope() as s:
        bl = await s.get(EmuBitrixLead, int(d.lead_.crm_id))
    assert d.category == "spam" and bl.fields["STATUS_ID"] == "JUNK"


async def test_real_avito_mode_uses_oauth_and_refreshes_token(client):
    tokens = iter(["t1", "t2"])
    sent = []

    def avito(req, body):
        path = req.url.path
        if path == "/token":
            assert body["grant_type"] == "client_credentials" and body["client_id"] == "cid"
            return httpx.Response(200, json={"access_token": next(tokens), "expires_in": 86400})
        if path.endswith("/chats/u2i-real"):
            return httpx.Response(200, json={"context": {"value": {"id": 42, "title": "Диван", "price": 15000,
                                                                   "url": "https://www.avito.ru/42"}},
                                             "users": [{"id": 9, "name": "Продавец"}, {"id": 1234, "name": "Вера"}]})
        if path.endswith("/messages"):
            if req.headers["authorization"] == "Bearer t1":
                return httpx.Response(401, json={"error": "expired"})
            sent.append(body["message"]["text"])
            return httpx.Response(200, json={"id": "m-out-1"})
        return httpx.Response(404)

    http.overrides["avito"] = httpx.MockTransport(Recorder(avito))
    await set_integrations(avito_mode="real", avito_client_id="cid", avito_client_secret="sec", avito_user_id="9")
    payload = {"id": "e1", "version": "v3.0.0", "timestamp": 1, "payload": {"type": "message", "value": {
        "id": "m-in-1", "chat_id": "u2i-real", "user_id": 9, "author_id": 1234, "created": 1, "type": "text",
        "content": {"text": "Добрый день, диван актуален? Хочу купить"}, "item_id": 42}}}
    assert (await client.post(HOOK, json=payload)).json()["result"] == "stored"
    await run_pending()
    d = await _dialog("u2i-real")
    assert d.item_title == "Диван" and d.item_price == 15000 and d.client_name == "Вера"
    assert len(sent) == 1 and "Вера" in sent[0]
    assert d.messages_[-1].avito_id == "m-out-1"
    # эмулятор в боевом режиме выключен
    assert (await client.get("/api/emulator/state")).status_code == 404


async def test_avito_send_failure_marks_message(client):
    await set_integrations(avito_mode="real", avito_client_id="cid", avito_client_secret="sec", avito_user_id="9")
    http.overrides["avito"] = httpx.MockTransport(lambda req: httpx.Response(400, json={"error": "invalid_client"}))
    payload = {"payload": {"type": "message", "value": {"id": "m1", "chat_id": "c1", "author_id": 5,
                                                        "type": "text", "content": {"text": "Хочу купить"}}}}
    await client.post(HOOK, json=payload)
    for _ in range(10):
        await run_pending()
        async with session_scope() as s:
            for j in (await s.scalars(select(Outbox).where(Outbox.status == "pending"))).all():
                j.next_at = j.created_at
    d = await _dialog("c1")
    bot = [m for m in d.messages_ if m.author == "bot"]
    assert bot and bot[0].status == "failed"


async def test_auto_reply_can_be_disabled(client):
    await set_behavior(auto_reply=False)
    chat = await buyer(client, ORDER)
    d = await _dialog(chat)
    assert [m.author for m in d.messages_] == ["client"] and d.draft


async def test_outbox_dedupes_crm_jobs():
    async with session_scope() as s:
        await outbox.enqueue(s, "crm_sync", {"dialog_id": 1}, dedupe=True)
        await outbox.enqueue(s, "crm_sync", {"dialog_id": 1}, dedupe=True)
        await outbox.enqueue(s, "crm_sync", {"dialog_id": 2}, dedupe=True)
        rows = (await s.scalars(select(Outbox))).all()
    assert len(rows) == 2
