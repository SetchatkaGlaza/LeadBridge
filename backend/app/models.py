"""Таблицы: диалоги с Авито, сообщения, заявки, очередь доставки, журнал, настройки и данные эмуляторов."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TS:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class Dialog(Base, TS):
    """Чат с покупателем на Авито (один chat_id = один диалог)."""
    __tablename__ = "dialogs"
    id: Mapped[int] = mapped_column(primary_key=True)
    chat_id: Mapped[str] = mapped_column(String(120), unique=True)
    avito_user_id: Mapped[str] = mapped_column(String(40), default="")      # id покупателя
    client_name: Mapped[str] = mapped_column(String(120), default="")       # имя из профиля Авито
    item_id: Mapped[str] = mapped_column(String(40), default="")
    item_title: Mapped[str] = mapped_column(String(255), default="")
    item_price: Mapped[int] = mapped_column(Integer, default=0)
    item_url: Mapped[str] = mapped_column(String(500), default="")
    category: Mapped[str] = mapped_column(String(20), default="question")   # order/price/complaint/spam/question
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    unread: Mapped[int] = mapped_column(Integer, default=0)
    auto_replied: Mapped[bool] = mapped_column(Boolean, default=False)
    draft: Mapped[str] = mapped_column(Text, default="")                    # черновик ответа для менеджера
    summary: Mapped[str] = mapped_column(Text, default="")                  # сводка «как от ИИ» для менеджера
    last_text: Mapped[str] = mapped_column(Text, default="")
    last_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    first_reply_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)  # скорость первого ответа
    manager_reply_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)  # когда ответил человек
    messages: Mapped[list["Message"]] = relationship(back_populates="dialog", cascade="all, delete-orphan",
                                                     order_by="Message.id")
    lead: Mapped["Lead | None"] = relationship(back_populates="dialog", cascade="all, delete-orphan",
                                               uselist=False)


class Message(Base, TS):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    dialog_id: Mapped[int] = mapped_column(ForeignKey("dialogs.id", ondelete="CASCADE"), index=True)
    avito_id: Mapped[str] = mapped_column(String(120), default="", index=True)
    direction: Mapped[str] = mapped_column(String(4))     # in / out
    author: Mapped[str] = mapped_column(String(20))       # client / bot / manager
    via: Mapped[str] = mapped_column(String(20), default="avito")  # avito / telegram / admin / auto
    text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), default="ok")  # ok / pending / failed
    dialog: Mapped[Dialog] = relationship(back_populates="messages")


class Lead(Base, TS):
    """Заявка, созданная из диалога. Хранит связь с лидом в Битрикс24."""
    __tablename__ = "leads"
    id: Mapped[int] = mapped_column(primary_key=True)
    dialog_id: Mapped[int] = mapped_column(ForeignKey("dialogs.id", ondelete="CASCADE"), unique=True)
    title: Mapped[str] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(String(120), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    email: Mapped[str] = mapped_column(String(160), default="")
    budget: Mapped[int] = mapped_column(Integer, default=0)
    category: Mapped[str] = mapped_column(String(20), default="question")
    status: Mapped[str] = mapped_column(String(12), default="new")  # new / work / won / lost / spam
    crm_id: Mapped[str] = mapped_column(String(40), default="")
    crm_url: Mapped[str] = mapped_column(String(500), default="")
    crm_error: Mapped[str] = mapped_column(Text, default="")
    crm_msg_id: Mapped[int] = mapped_column(Integer, default=0)       # до какого сообщения диалог уже в CRM
    crm_fields: Mapped[dict] = mapped_column(JSON, default=dict)      # что уже записано в лид (имя, телефон, статус)
    dialog: Mapped[Dialog] = relationship(back_populates="lead")


class Outbox(Base, TS):
    """Очередь доставки во внешние сервисы с повторами: сбой Битрикс24 или Telegram не теряет заявку."""
    __tablename__ = "outbox"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(30), index=True)  # crm_lead / crm_comment / crm_status / tg_notify / avito_send
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(12), default="pending", index=True)  # pending / done / failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    last_error: Mapped[str] = mapped_column(Text, default="")
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Event(Base, TS):
    """Журнал: что пришло, что ушло, ошибки интеграций. Показывается в админке."""
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(20), index=True)  # avito / bitrix / telegram / system
    level: Mapped[str] = mapped_column(String(8), default="info")  # info / ok / warn / error
    text: Mapped[str] = mapped_column(Text)
    dialog_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)


class TgLink(Base, TS):
    """Связь сообщения бота в Telegram с диалогом: по ответу (Reply) менеджера находим нужный чат Авито."""
    __tablename__ = "tg_links"
    __table_args__ = (UniqueConstraint("tg_chat_id", "tg_message_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tg_chat_id: Mapped[str] = mapped_column(String(40))
    tg_message_id: Mapped[int] = mapped_column(Integer)
    dialog_id: Mapped[int] = mapped_column(ForeignKey("dialogs.id", ondelete="CASCADE"), index=True)


class TgFeed(Base, TS):
    """Копия уведомлений Telegram для админки (лента «Как это видит менеджер») и демо без токена."""
    __tablename__ = "tg_feed"
    id: Mapped[int] = mapped_column(primary_key=True)
    dialog_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    direction: Mapped[str] = mapped_column(String(4), default="out")  # out - бот написал, in - менеджер
    text: Mapped[str] = mapped_column(Text)
    buttons: Mapped[list] = mapped_column(JSON, default=list)
    delivered: Mapped[bool] = mapped_column(Boolean, default=False)


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[dict | list | str | int | bool | None] = mapped_column(JSON)


# --- данные встроенных эмуляторов -----------------------------------------------------------------

class EmuItem(Base, TS):
    """Объявление в эмуляторе Авито."""
    __tablename__ = "emu_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(255))
    price: Mapped[int] = mapped_column(Integer, default=0)
    city: Mapped[str] = mapped_column(String(80), default="Вологда")
    image: Mapped[str] = mapped_column(String(40), default="")  # ключ картинки во фронтенде


class EmuChat(Base, TS):
    """Чат покупателя с продавцом в эмуляторе Авито."""
    __tablename__ = "emu_chats"
    id: Mapped[str] = mapped_column(String(120), primary_key=True)  # u2i-...
    item_id: Mapped[int] = mapped_column(ForeignKey("emu_items.id"))
    buyer_id: Mapped[str] = mapped_column(String(40))
    buyer_name: Mapped[str] = mapped_column(String(120))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class EmuMessage(Base, TS):
    __tablename__ = "emu_messages"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    chat_id: Mapped[str] = mapped_column(ForeignKey("emu_chats.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[str] = mapped_column(String(40))
    text: Mapped[str] = mapped_column(Text)
    webhook_status: Mapped[str] = mapped_column(String(12), default="")  # для входящих: sent / failed


class EmuBitrixLead(Base, TS):
    """Лид во встроенном эмуляторе Битрикс24 (если вебхук портала не указан)."""
    __tablename__ = "emu_bitrix_leads"
    id: Mapped[int] = mapped_column(primary_key=True)
    fields: Mapped[dict] = mapped_column(JSON, default=dict)
    comments: Mapped[list] = mapped_column(JSON, default=list)
