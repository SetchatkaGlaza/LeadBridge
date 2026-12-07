"""Журнал событий для админки."""
from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Event

log = logging.getLogger("leadbridge")


async def log_event(s: AsyncSession, source: str, text: str, level: str = "info",
                    dialog_id: int | None = None, data: dict | None = None) -> None:
    s.add(Event(source=source, level=level, text=text[:2000], dialog_id=dialog_id, data=data or {}))
    getattr(log, {"error": "error", "warn": "warning"}.get(level, "info"))("[%s] %s", source, text)
