"""Разбор сообщений без нейросети: тип обращения, телефон, имя, бюджет и шаблоны ответов."""
from datetime import datetime

import pytest

from app.services import rules
from app.services.templates import DEFAULT_TEMPLATES, greeting, is_work_time, pick_variant, render


@pytest.mark.parametrize("text,cat", [
    ("Здравствуйте! Шкаф ещё актуален? Хочу купить, нужна доставка", "order"),
    ("Отложите до субботы, заберу сам", "order"),
    ("Какая последняя цена? Торг уместен?", "price"),
    ("Сколько стоит с доставкой?", "price"),
    ("Пришёл с трещиной, верните деньги! Это обман", "complaint"),
    ("Хочу купить ещё один, но прошлый сломался - это брак, верните деньги", "complaint"),
    ("Заработок без вложений, переходи t.me/xxx", "spam"),
    ("Служба безопасности Авито: подтвердите аккаунт http://x.example", "spam"),
    ("Подскажите, из какого материала столешница?", "question"),
    ("ок", "question"),
])
def test_classify(text, cat):
    assert rules.classify(text).category == cat


def test_confidence_is_lower_for_weak_signal():
    strong = rules.classify("Хочу купить, беру, заберу сегодня, доставка нужна")
    weak = rules.classify("Актуально?")
    nothing = rules.classify("Привет")
    assert strong.confidence > weak.confidence > 0
    assert nothing.category == "question" and nothing.confidence <= 0.4


def test_custom_keywords():
    kw = {c: {} for c in rules.CATEGORIES}
    kw["order"] = {"забронируйте": 5}
    assert rules.classify("Забронируйте на завтра", kw).category == "order"
    assert rules.classify("Сколько стоит?", kw).category == "question"


@pytest.mark.parametrize("text,phone", [
    ("мой номер +7 921 123-45-67", "+7 (921) 123-45-67"),
    ("звоните 89211234567", "+7 (921) 123-45-67"),
    ("8 (921) 123 45 67 после 18", "+7 (921) 123-45-67"),
    ("тел.9211234567", "+7 (921) 123-45-67"),
    ("цена 34900 руб, артикул 123456", ""),
])
def test_phone(text, phone):
    assert rules.extract_phone(text) == phone


@pytest.mark.parametrize("text,name", [
    ("Здравствуйте, меня зовут Анна", "Анна"),
    ("Это Сергей, по поводу шкафа", "Сергей"),
    ("Я Ольга. Можно доставку?", "Ольга"),
    ("Отложите до субботы\n— Игорь", "Игорь"),
    ("Я хочу купить шкаф", ""),
    ("Это Шкаф-купе ещё продаётся?", ""),
    ("Здравствуйте, это Мебель. Шкаф актуален?", ""),   # «Мебель» - не имя: нет в словаре имён
    ("Меня зовут Ростислава", "Ростислава"),             # после «меня зовут» - любое имя, даже редкое
])
def test_name(text, name):
    assert rules.extract_name(text) == name


@pytest.mark.parametrize("text,budget", [
    ("Готов взять за 30 тыс", 30000),
    ("бюджет до 25 000 руб", 25000),
    ("отдадите за 28к?", 28000),
    ("кухня 45 000 ₽ подойдёт", 45000),
    ("в пределах 1,5 млн", 1500000),
    ("сделаете за 2 дня?", 0),
    ("31500", 0),
])
def test_budget(text, budget):
    assert rules.extract_budget(text) == budget


def test_merge_keeps_earlier_data():
    a = rules.extract("Меня зовут Анна, +7 921 123-45-67")
    b = rules.extract("Нужна доставка, бюджет 30 тыс")
    m = a.merge(b)
    assert (m.name, m.phone, m.budget, m.delivery) == ("Анна", "+7 (921) 123-45-67", 30000, True)


def test_summary_mentions_what_to_ask():
    data = rules.extract("Хочу купить. Это Анна")
    s = rules.summary("order", data, "", "Шкаф-купе", "")
    assert "Анна хочет купить «Шкаф-купе»" in s and "Уточнить: телефон, способ получения" in s


WH = {"enabled": True, "from": "09:00", "to": "20:00", "days": [1, 2, 3, 4, 5]}


def test_greeting_and_work_hours():
    assert greeting(datetime(2026, 12, 1, 9, 0)) == "Доброе утро"
    assert greeting(datetime(2026, 12, 1, 14, 0)) == "Добрый день"
    assert greeting(datetime(2026, 12, 1, 19, 0)) == "Добрый вечер"
    assert greeting(datetime(2026, 12, 1, 2, 0)) == "Здравствуйте"
    assert is_work_time(datetime(2026, 12, 1, 10, 0), WH)          # вторник
    assert not is_work_time(datetime(2026, 12, 6, 10, 0), WH)      # воскресенье
    assert not is_work_time(datetime(2026, 12, 1, 21, 0), WH)


def _render(text, when, tpl="auto", cat="order", name=""):
    return render(DEFAULT_TEMPLATES[cat][tpl], seed="chat-1", data=rules.extract(text), client_name=name,
                  item="Шкаф-купе", price=34900, work_hours=WH, behavior={}, now=when)


def test_auto_reply_personal_and_offhours():
    day = _render("Хочу купить, я Анна, 89211234567", datetime(2026, 12, 1, 14, 0))
    assert day.startswith("Добрый день, Анна!") and "«Шкаф-купе»" in day
    assert "+7 (921) 123-45-67 в течение 15 минут" in day and "нерабочее" not in day
    night = _render("Хочу купить", datetime(2026, 12, 1, 23, 30))
    assert night.startswith("Здравствуйте!") and "номер телефона" in night and "менеджер ответит с 09:00" in night
    assert "{" not in day + night


def test_draft_uses_budget_and_delivery():
    d = _render("Скидку сделаете? Бюджет до 30 тыс", datetime(2026, 12, 1, 14, 0), "draft", "price")
    assert "34 900 ₽" in d and "Ваш бюджет 30 000 ₽" in d
    o = _render("Беру, нужна доставка", datetime(2026, 12, 1, 14, 0), "draft", "order")
    assert "Доставим за 1-2 дня" in o


def test_profile_nickname_is_not_used_as_name():
    t = _render("Хочу купить", datetime(2026, 12, 1, 14, 0), name="Мебель_Опт_2000")
    assert t.startswith("Добрый день!")


def test_variants_are_stable_per_chat():
    tpl = "Вариант А\n---\nВариант Б\n---\nВариант В"
    picks = {pick_variant(tpl, f"chat-{i}") for i in range(30)}
    assert picks == {"Вариант А", "Вариант Б", "Вариант В"}
    assert pick_variant(tpl, "chat-7") == pick_variant(tpl, "chat-7")
