"""Админка: вход, сводка, диалоги, настройки, песочница правил, подключения, выгрузка, демо."""
import httpx

from app.integrations import http

from .conftest import Recorder, buyer, fake_telegram, set_integrations

ORDER = "Хочу купить шкаф, доставка нужна. Я Анна, 89211234567"


async def test_login(client):
    assert (await client.post("/api/auth/login", json={"login": "admin", "password": "no"})).status_code == 401
    assert (await client.get("/api/admin/stats")).status_code == 401


async def test_stats_and_dialogs(admin):
    await buyer(admin, ORDER)
    await buyer(admin, "Какая последняя цена?", item_id=3, name="Дмитрий")
    await buyer(admin, "Заработок без вложений t.me/x", name="Спамер")
    st = (await admin.get("/api/admin/stats?days=7")).json()
    assert st["kpi"]["dialogs"] == 3 and st["kpi"]["leads"] == 2 and st["kpi"]["spam"] == 1
    assert st["kpi"]["crm"] == 2 and st["kpi"]["phones"] == 1 and st["kpi"]["auto"] == 2
    assert len(st["by_day"]) == 7 and sum(st["by_hour"]) == 3
    assert {c["key"]: c["value"] for c in st["by_category"]}["price"] == 1
    rows = (await admin.get("/api/admin/dialogs?category=order")).json()
    assert len(rows) == 1 and rows[0]["phone"] == "+7 (921) 123-45-67" and rows[0]["unread"] == 1
    assert len((await admin.get("/api/admin/dialogs?q=Дмитрий")).json()) == 1
    d = (await admin.get(f"/api/admin/dialogs/{rows[0]['id']}")).json()
    assert d["extracted"]["delivery"] and d["lead"]["crm_id"] and d["draft"] and d["events"]
    assert (await admin.get("/api/admin/dialogs?unread=true")).json()[0]["id"] != rows[0]["id"]  # прочитан
    sysinfo = (await admin.get("/api/admin/system")).json()
    assert sysinfo["avito"] == "emulator" and sysinfo["bitrix"] == "emulator" and sysinfo["telegram"] == "feed"


async def test_change_category_and_status(admin):
    await buyer(admin, "Подскажите размеры", name="Ольга")
    did = (await admin.get("/api/admin/dialogs")).json()[0]["id"]
    assert (await admin.post(f"/api/admin/dialogs/{did}/category", json={"category": "bad"})).status_code == 400
    assert (await admin.post(f"/api/admin/dialogs/{did}/category", json={"category": "order"})).status_code == 200
    assert (await admin.post(f"/api/admin/dialogs/{did}/status", json={"status": "won"})).status_code == 200
    leads = (await admin.get("/api/admin/leads")).json()
    assert leads[0]["category"] == "order" and leads[0]["status"] == "won"
    from app.services.outbox import run_pending
    await run_pending()
    crm = (await admin.get("/api/admin/emu-bitrix/leads")).json()
    assert crm[0]["status"] == "PROCESSED"


async def test_settings_roundtrip_and_validation(admin):
    s = (await admin.get("/api/admin/settings")).json()
    assert set(s["templates"]) == {"order", "price", "complaint", "question", "spam"} and s["placeholders"]
    kw = s["keywords"]
    kw["order"]["забронируйте"] = 50
    assert (await admin.put("/api/admin/settings/keywords", json=kw)).status_code == 200
    s2 = (await admin.get("/api/admin/settings")).json()
    assert s2["keywords"]["order"]["забронируйте"] == 10     # вес ограничен 1..10
    assert (await admin.put("/api/admin/settings/keywords", json={"vip": {"a": 1}})).status_code == 400
    assert (await admin.put("/api/admin/settings/unknown", json={})).status_code == 404
    t = s["templates"]
    t["order"]["auto"] = "Привет{name_comma}! Ваш заказ «{item}» принят."
    await admin.put("/api/admin/settings/templates", json=t)
    await admin.put("/api/admin/settings/behavior", json={"manager_name": "Ирина"})
    s3 = (await admin.get("/api/admin/settings")).json()
    assert s3["behavior"]["manager_name"] == "Ирина" and s3["behavior"]["auto_reply"] is True
    await buyer(admin, "Хочу купить. Меня зовут Вера")
    d = (await admin.get("/api/admin/dialogs")).json()[0]
    full = (await admin.get(f"/api/admin/dialogs/{d['id']}")).json()
    assert full["messages"][1]["text"] == "Привет, Вера! Ваш заказ «Шкаф-купе Кедр 180 см, зеркальный» принят."


async def test_rules_sandbox(admin):
    r = (await admin.post("/api/admin/rules/test", json={"text": "Скидку сделаете? Бюджет до 30 тыс. Это Павел"})).json()
    assert r["category"] == "price" and r["extracted"]["budget"] == 30000 and r["extracted"]["name"] == "Павел"
    assert "Павел" in r["auto"] and "30 000 ₽" in r["draft"] and r["hits"]["price"]


async def test_integrations_masking_and_checks(admin):
    bad = await admin.put("/api/admin/integrations", json={"bitrix_webhook": "http://x.ru/rest"})
    assert bad.status_code == 400
    r = (await admin.put("/api/admin/integrations", json={
        "bitrix_webhook": "https://demo.bitrix24.ru/rest/1/abcdef123456", "tg_bot_token": "123456:ABCDEFGHIJ",
        "tg_chat_id": "555"})).json()
    assert r["bitrix_webhook"] == "https://demo.bitrix24.ru/rest/1/ab•••56/" and "ABCDEFGHIJ" not in r["tg_bot_token"]
    assert r["webhook_url"] == "http://test/api/avito/webhook/hook-secret"
    # маска при сохранении не затирает настоящий секрет
    await admin.put("/api/admin/integrations", json={"bitrix_webhook": r["bitrix_webhook"], "tg_chat_id": "555,777"})

    def portal(req, body):
        method = req.url.path.rsplit("/", 1)[-1]
        assert req.url.path.startswith("/rest/1/abcdef123456/")
        data = {"profile.json": {"NAME": "Валерий", "LAST_NAME": "К."}, "scope.json": ["crm", "im"],
                "crm.status.list.json": [{"STATUS_ID": "OTHER", "NAME": "Другое"}], "crm.status.add.json": 9}
        return httpx.Response(200, json={"result": data[method]})

    rec = Recorder(portal)
    http.overrides["bitrix"] = httpx.MockTransport(rec)
    res = (await admin.post("/api/admin/integrations/bitrix/check?create_source=true")).json()
    assert res["ok"] and res["user"] == "Валерий К." and res["source"] == "AVITO"
    assert rec.calls[-1][1]["fields"]["NAME"] == "Авито"
    assert (await admin.get("/api/admin/integrations")).json()["bitrix_source_id"] == "AVITO"

    tg = fake_telegram()
    res = (await admin.post("/api/admin/integrations/telegram/check")).json()
    assert res["ok"] and res["bot"] == "lead_test_bot" and tg.methods().count("sendMessage") == 2
    res = (await admin.post("/api/admin/integrations/avito/check?subscribe=true")).json()
    assert res["ok"] and res["emulated"]


async def test_bitrix_check_reports_tariff_problem(admin):
    await set_integrations(bitrix_webhook="https://demo.bitrix24.ru/rest/1/abc/")
    http.overrides["bitrix"] = httpx.MockTransport(lambda req: httpx.Response(
        402, json={"error": "PAYMENT_REQUIRED", "error_description": "REST is available only on commercial plans"}))
    res = (await admin.post("/api/admin/integrations/bitrix/check")).json()
    assert not res["ok"] and "BitrixGPT + Маркетплейс" in res["error"]


async def test_leads_csv(admin):
    await buyer(admin, ORDER)
    r = await admin.get("/api/admin/leads.csv")
    assert r.status_code == 200 and "+7 (921) 123-45-67" in r.text and r.text.startswith("\ufeff№;")


async def test_public_demo_only_in_emulator_mode(client):
    await buyer(client, ORDER)
    assert len((await client.get("/api/demo/feed")).json()) == 1
    assert len((await client.get("/api/demo/bitrix")).json()) == 1
    await set_integrations(avito_mode="real")
    assert (await client.get("/api/demo/feed")).status_code == 404
    assert (await client.get("/api/emulator/scenarios")).status_code == 404


async def test_bitrix_emulator_protocol(client):
    base = "/emulator/bitrix/rest/1/demo-webhook"
    r = await client.post(f"{base}/crm.lead.add.json", json={"fields": {"TITLE": "Тест", "PHONE": [{"VALUE": "1"}]}})
    lead_id = r.json()["result"]
    await client.post(f"{base}/crm.lead.update.json", json={"id": lead_id, "fields": {"PHONE": [{"VALUE": "2"}]}})
    got = (await client.post(f"{base}/crm.lead.get.json", json={"id": lead_id})).json()["result"]
    assert [p["VALUE"] for p in got["PHONE"]] == ["1", "2"] and got["STATUS_ID"] == "NEW"
    assert (await client.post(f"{base}/crm.lead.add.json", json={"fields": {}})).json()["error_description"]
    assert (await client.post("/emulator/bitrix/rest/1/wrong/profile.json")).status_code == 401
    assert (await client.post(f"{base}/crm.deal.add.json")).json()["error"] == "ERROR_METHOD_NOT_FOUND"


async def test_demo_reset(admin):
    r = await admin.post("/api/admin/demo/reset")
    assert r.status_code == 200
    st = (await admin.get("/api/admin/stats?days=14")).json()
    assert st["kpi"]["dialogs"] >= 30 and st["kpi"]["crm"] >= 25
    assert len((await admin.get("/api/admin/dialogs?unread=true")).json()) == 3
