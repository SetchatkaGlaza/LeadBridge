"""Настройки из переменных окружения и файла .env (см. .env.example в корне проекта).

Всё, что касается подключений (Авито, Битрикс24, Telegram) и правил автоответа, можно поменять
в админке: значения из админки хранятся в базе и важнее значений из .env.
"""
from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent
APP_DIR = BACKEND_DIR / "app"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(ROOT_DIR / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Публичный адрес сервиса: на него Авито шлёт вебхуки, из него собираются ссылки
    public_url: str = "http://localhost:8050"

    # Админка
    admin_login: str = "admin"
    admin_password: str = "admin123"
    jwt_secret: str = ""
    jwt_ttl_hours: int = 72

    # База
    database_url: str = ""
    data_dir: Path = BACKEND_DIR / "data"

    # Авито: emulator - встроенный эмулятор (работает сразу), real - настоящий api.avito.ru
    avito_mode: str = "emulator"
    avito_client_id: str = ""
    avito_client_secret: str = ""
    avito_user_id: str = ""
    avito_api_url: str = "https://api.avito.ru"
    webhook_secret: str = ""               # часть адреса вебхука /api/avito/webhook/<секрет>

    # Битрикс24: входящий вебхук вида https://<портал>.bitrix24.ru/rest/1/<код>/
    bitrix_webhook: str = ""

    # Telegram: бот для уведомлений и ответов менеджера
    tg_bot_token: str = ""
    tg_chat_id: str = ""                   # один или несколько id через запятую
    tg_api_url: str = "https://api.telegram.org"
    tg_polling: bool = True                # опрос getUpdates (не нужен публичный адрес)

    # Компания в автоответах и демо-данных
    company_name: str = "Мастерская мебели «Кедр»"
    timezone: str = "Europe/Moscow"

    http_timeout: float = 20.0
    cors_origins: str = "*"
    seed_demo: bool = True
    demo_reset: bool = True                # кнопка «Вернуть демо-данные» в админке; на проде выключить
    port: int = 8050
    background_tasks: bool = True          # очередь доставки и опрос Telegram в фоне; в тестах выключено

    @field_validator("data_dir", mode="before")
    @classmethod
    def _data_dir(cls, v):
        p = Path(v) if v else BACKEND_DIR / "data"
        if not p.is_absolute():
            p = (ROOT_DIR / p).resolve()
        return p

    @property
    def db_url(self) -> str:
        url = self.database_url.strip()
        if not url:
            return f"sqlite+aiosqlite:///{self.data_dir / 'leadbridge.db'}"
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://"):]
        if url.startswith("postgresql://"):
            url = "postgresql+asyncpg://" + url[len("postgresql://"):]
        if url.startswith("sqlite:///"):
            url = "sqlite+aiosqlite:///" + url[len("sqlite:///"):]
        return url

    @property
    def base_url(self) -> str:
        return self.public_url.rstrip("/")

    def _secret_file(self, name: str, nbytes: int) -> str:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        f = self.data_dir / name
        if not f.exists():
            f.write_text(secrets.token_urlsafe(nbytes))
        return f.read_text().strip()

    def get_jwt_secret(self) -> str:
        return self.jwt_secret or self._secret_file(".jwt_secret", 48)

    def get_webhook_secret(self) -> str:
        return self.webhook_secret or self._secret_file(".webhook_secret", 18)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
