"""HTTP-клиенты для интеграций.

Встроенные эмуляторы (Авито, Битрикс24) вызываются по настоящему HTTP-протоколу, но без сети:
запрос уходит прямо в это же приложение через ASGI. Так код интеграций одинаковый для эмулятора и
боевого режима, а демо работает даже без интернета. В тестах внешние сервисы подменяются через `overrides`.
"""
from __future__ import annotations

import httpx

from ..config import settings

# имя сервиса -> транспорт (тесты подставляют httpx.MockTransport вместо настоящего api.telegram.org)
overrides: dict[str, httpx.AsyncBaseTransport] = {}
LOCAL_BASE = "http://leadbridge.local"


def client(service: str, *, emulated: bool = False, base_url: str = "") -> httpx.AsyncClient:
    if service in overrides:
        return httpx.AsyncClient(transport=overrides[service], base_url=base_url or LOCAL_BASE,
                                 timeout=settings.http_timeout)
    if emulated:
        from ..main import app  # поздний импорт: приложение уже создано к моменту вызова

        return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=base_url or LOCAL_BASE,
                                 timeout=settings.http_timeout)
    return httpx.AsyncClient(base_url=base_url, timeout=settings.http_timeout)
