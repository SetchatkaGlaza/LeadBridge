"""Точка входа: вебхуки, API админки, эмуляторы Авито и Битрикс24 и собранный фронтенд в одном процессе."""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select

from .api import admin, hooks
from .config import APP_DIR, settings
from .db import init_db, session_scope
from .emulator import avito as emu_avito
from .emulator import bitrix as emu_bitrix
from .models import EmuItem
from .services import outbox, store, tgbot

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("leadbridge")
for noisy in ("httpx", "httpcore"):
    logging.getLogger(noisy).setLevel(logging.WARNING)
WEB_DIR = APP_DIR / "web"


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    async with session_scope() as s:
        empty = not await s.scalar(select(func.count(EmuItem.id)))
        cfg = await store.integrations(s)
    tasks: list[asyncio.Task] = []
    if settings.background_tasks:
        tasks.append(asyncio.create_task(outbox.worker()))
        if settings.tg_polling:
            tasks.append(asyncio.create_task(tgbot.poller()))
    if settings.seed_demo and empty:
        log.info("Пустая база: загружаю демо-объявления и историю диалогов…")
        from .seed import seed

        await seed()
    if settings.admin_password == "admin123":
        log.warning("Стандартный пароль админки! Смените ADMIN_PASSWORD в .env перед публикацией")
    log.info("LeadBridge: http://localhost:%s  админка: /admin (логин %s)  Авито: %s  Битрикс24: %s  Telegram: %s",
             settings.port, settings.admin_login, "эмулятор /avito" if cfg.emulator else "api.avito.ru",
             "портал" if cfg.get("bitrix_webhook") else "эмулятор /bitrix",
             "бот" if cfg.get("tg_bot_token") else "лента в админке")
    yield
    for t in tasks:
        t.cancel()


app = FastAPI(title="LeadBridge API", version="1.0.0", lifespan=lifespan,
              description="Заявки из чатов Авито в Битрикс24 и Telegram. Вебхук Авито: "
                          "/api/avito/webhook/{secret}, админка: /api/admin (POST /api/auth/login → Bearer-токен).")

app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
                   allow_methods=["GET", "POST", "PUT"], allow_headers=["Content-Type", "Authorization"])

for r in (hooks.router, admin.auth_router, admin.router, admin.demo_router, emu_avito.api, emu_avito.ui,
          emu_bitrix.router):
    app.include_router(r)

if (WEB_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=WEB_DIR / "assets"), name="assets")


@app.middleware("http")
async def headers(request: Request, call_next):
    resp = await call_next(request)
    if request.url.path.startswith("/admin"):
        resp.headers["X-Frame-Options"] = "SAMEORIGIN"
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    return resp


@app.get("/health", include_in_schema=False)
async def health():
    return {"ok": True}


@app.get("/{path:path}", include_in_schema=False)
async def spa(path: str):
    """Собранный фронтенд: /, /avito, /bitrix, /demo, /admin/*."""
    if path.startswith(("api/", "emulator/")):
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    f = WEB_DIR / path
    if path and f.is_file() and WEB_DIR in f.resolve().parents:
        return FileResponse(f)
    index = WEB_DIR / "index.html"
    if index.exists():
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return JSONResponse({"detail": "Фронтенд не собран: cd frontend && npm install && npm run build"}, status_code=503)
