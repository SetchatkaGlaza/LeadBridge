"""Разбор входящего сообщения без нейросети: тип обращения, имя, телефон, бюджет, краткая сводка.

Классификатор - взвешенные ключевые слова (начала слов, чтобы ловить «куплю/купить/покупаю»).
Списки слов редактируются в админке, здесь только значения по умолчанию.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

CATEGORIES = {
    "order": "Заказ",
    "price": "Вопрос цены",
    "complaint": "Жалоба",
    "spam": "Спам",
    "question": "Вопрос",
}

# слово или фраза -> вес; «*» в конце не нужен: всё и так ищется как начало слова
DEFAULT_KEYWORDS: dict[str, dict[str, int]] = {
    "order": {
        "куплю": 3, "купить": 3, "покупа": 2, "беру": 3, "возьму": 3, "заказ": 3, "оформ": 2,
        "заберу": 3, "забрать": 2, "заброниру": 3, "бронь": 2, "отложите": 3, "доставк": 2,
        "привез": 2, "самовывоз": 2, "когда можно": 1, "готов купить": 4, "хочу купить": 4,
        "договорились": 2, "оплат": 1, "предоплат": 2, "адрес": 1, "актуальн": 1, "в наличии": 1,
    },
    "price": {
        "цена": 3, "цену": 3, "стоимост": 3, "сколько стоит": 4, "сколько будет": 3, "почем": 3,
        "скидк": 3, "торг": 3, "дешевле": 3, "уступ": 3, "последняя цена": 4, "подвинет": 3,
        "за сколько": 3, "прайс": 3, "бюджет": 2, "дорого": 2, "окончательн": 1,
    },
    "complaint": {
        "брак": 4, "сломал": 4, "слома": 3, "не работает": 4, "возврат": 3, "верните": 4,
        "вернуть деньги": 5, "обман": 5, "претенз": 4, "жалоб": 4, "ужасн": 3, "кошмар": 3,
        "недоволен": 4, "недовольна": 4, "царапин": 3, "трещин": 3, "не тот": 2, "разочарован": 4,
        "не пришел": 3, "не пришла": 3, "опозда": 2, "хамств": 4, "суд": 2, "роспотребнадзор": 5,
    },
    "spam": {
        "заработ": 3, "доход от": 3, "пассивн": 3, "крипт": 4, "инвест": 3, "казино": 5, "ставки": 3,
        "продвижение": 3, "раскрут": 3, "реклам": 2, "подписчик": 3, "переходи": 3, "по ссылке": 3,
        "http": 3, "www.": 3, "t.me/": 4, "whatsapp": 2, "ватсап": 2, "без вложений": 5,
        "выиграл": 4, "приз": 2, "розыгрыш": 3, "оператор авито": 4, "служба безопасности": 4,
        "код из смс": 5, "подтвердите": 2, "предлагаю услуги": 4,
    },
    "question": {
        "размер": 2, "материал": 2, "цвет": 2, "какой": 1, "какая": 1, "какие": 1, "есть ли": 2,
        "подскажите": 2, "можно ли": 2, "гарант": 2, "срок": 1, "фото": 1, "характеристик": 2,
        "из чего": 2, "сколько времени": 2, "где": 1, "почему": 1,
    },
}

NAME_STOP = {
    "хочу", "хотел", "хотела", "можно", "здравствуйте", "добрый", "привет", "интересует", "подскажите",
    "готов", "готова", "бы", "не", "по", "из", "на", "тут", "здесь", "очень", "сейчас", "уже", "снова",
    "покупатель", "клиент", "заказчик", "мастер", "менеджер", "день", "вечер", "утро", "спасибо",
    "звоню", "пишу", "буду", "рад", "рада", "согласен", "согласна", "недоволен", "недовольна",
}


# частые русские имена: после «я/это» принимаем только их, после «меня зовут» - любое слово с большой буквы
COMMON_NAMES = set("""
александр алексей анатолий андрей антон аркадий арсений артём артем борис вадим валентин валерий василий виктор
виталий владимир владислав всеволод вячеслав геннадий георгий герман глеб григорий даниил данил денис дмитрий
евгений егор иван игорь илья кирилл константин лев леонид максим марк матвей михаил никита николай олег павел пётр
петр роман руслан святослав семён семен сергей станислав степан тимофей тимур фёдор федор филипп эдуард юрий ярослав
александра алёна алена алина алиса алла анастасия ангелина анна антонина валентина валерия вера вероника виктория
галина дарья диана ева евгения екатерина елена елизавета жанна зинаида злата зоя инна ирина карина кира кристина
ксения лариса лилия любовь людмила маргарита марина мария милана надежда наталья наталия нина оксана ольга полина
раиса регина светлана снежана софия софья таисия тамара татьяна ульяна юлия яна ярослава
""".split())


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().replace("ё", "е")).strip()


@dataclass
class Classified:
    category: str
    confidence: float
    scores: dict[str, int]
    hits: dict[str, list[str]] = field(default_factory=dict)


def _compile(word: str) -> re.Pattern:
    w = norm(word)
    if not re.match(r"\w", w):
        return re.compile(re.escape(w))
    return re.compile(r"(?<![\w])" + re.escape(w))


_cache: dict[str, re.Pattern] = {}


def _pat(word: str) -> re.Pattern:
    p = _cache.get(word)
    if p is None:
        p = _cache[word] = _compile(word)
    return p


def classify(text: str, keywords: dict[str, dict[str, int]] | None = None) -> Classified:
    """Тип обращения и уверенность 0..1. Если ничего не нашлось - «Вопрос» с низкой уверенностью."""
    kw = keywords or DEFAULT_KEYWORDS
    t = norm(text)
    scores: dict[str, int] = {}
    hits: dict[str, list[str]] = {}
    for cat, words in kw.items():
        s = 0
        for w, weight in words.items():
            if _pat(w).search(t):
                s += int(weight)
                hits.setdefault(cat, []).append(w)
        scores[cat] = s
    # ссылки и много восклицательных знаков - типичный спам
    if re.search(r"https?://|www\.|t\.me/|bit\.ly", t) and scores.get("order", 0) < 3:
        scores["spam"] = scores.get("spam", 0) + 3
    # жалоба важнее заказа и цены: недовольному клиенту нужен человек, а не прайс
    if scores.get("complaint", 0) >= 4:
        scores["complaint"] += 3
    if "?" in text and not any(scores.get(c, 0) for c in ("order", "price", "complaint", "spam")):
        scores["question"] = scores.get("question", 0) + 1
    total = sum(scores.values())
    best = max(scores, key=lambda c: (scores[c], c == "question")) if total else "question"
    if not scores.get(best):
        return Classified("question", 0.35, scores, hits)
    share = scores[best] / total
    conf = max(0.3, min(0.98, 0.5 * share + 0.5 * min(scores[best], 12) / 12))
    return Classified(best, round(conf, 2), scores, hits)


# --- извлечение данных ----------------------------------------------------------------------------

_PHONE = re.compile(r"(?<!\d)(?:\+?7|8)?[\s\-\u2012\u2013(]*\(?(9\d{2})\)?[\s\-\u2012\u2013)]*(\d{3})[\s\-\u2013]*(\d{2})[\s\-\u2013]*(\d{2})(?!\d)")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_NAME_PATTERNS = [
    re.compile(r"(?i:меня зовут|зовут меня|мое имя|моё имя)\s+([А-ЯЁ][а-яё]{1,20})"),
    re.compile(r"(?:^|[.!,\s])(?i:я|это)\s+[-—]?\s*([А-ЯЁ][а-яё]{2,20})(?=[\s,.!]|$)"),
    re.compile(r"(?i:с уважением|спасибо)[,!.]?\s+([А-ЯЁ][а-яё]{2,20})\s*[.!]?\s*$"),
    re.compile(r"(?:^|\n)\s*[—–-]\s*([А-ЯЁ][а-яё]{2,20})\s*$"),
]
_BUDGET = [
    re.compile(r"(?:бюджет|до|за|не дороже|не больше|максимум|в пределах)\s*(\d{1,3}(?:[ \u00a0]?\d{3})+|\d+(?:[.,]\d+)?)\s*(млн\w*|к|тыс\w*|т\.?\s?р|р\b|руб\w*|₽)?", re.I),
    re.compile(r"(\d{1,3}(?:[ \u00a0]?\d{3})+|\d+(?:[.,]\d+)?)\s*(млн\w*|к|тыс\w*|т\.?\s?р|руб\w*|₽)", re.I),
]


def format_phone(d10: str) -> str:
    return f"+7 ({d10[:3]}) {d10[3:6]}-{d10[6:8]}-{d10[8:]}"


def extract_phone(text: str) -> str:
    m = _PHONE.search(text)
    return format_phone("".join(m.groups())) if m else ""


def extract_email(text: str) -> str:
    m = _EMAIL.search(text)
    return m.group(0).rstrip(".") if m else ""


def extract_name(text: str) -> str:
    for i, p in enumerate(_NAME_PATTERNS):
        for m in p.finditer(text.strip()):
            cand = m.group(1)
            if cand.lower() in NAME_STOP:
                continue
            if i == 0 or cand.lower() in COMMON_NAMES:
                return cand
    return ""


def extract_budget(text: str) -> int:
    for p in _BUDGET:
        for m in p.finditer(text):
            raw, unit = m.group(1), (m.group(2) or "").lower()
            try:
                val = float(raw.replace(" ", "").replace("\u00a0", "").replace(",", "."))
            except ValueError:
                continue
            if unit.startswith("млн"):
                val *= 1_000_000
            elif unit.startswith(("к", "тыс", "т")):
                val *= 1000
            if not unit and val < 1000:
                continue  # «до 5 дней», «за 2 часа» - не деньги
            if 500 <= val <= 50_000_000:
                return int(val)
    return 0


def wants_delivery(text: str) -> bool:
    return bool(re.search(r"доставк|привез|отправ\w* (?:в|до)|сдэк|cdek|почт", norm(text)))


@dataclass
class Extracted:
    name: str = ""
    phone: str = ""
    email: str = ""
    budget: int = 0
    delivery: bool = False

    def merge(self, other: "Extracted") -> "Extracted":
        """Новые данные дополняют старые (имя из 3-го сообщения не стирает телефон из 1-го)."""
        return Extracted(name=other.name or self.name, phone=other.phone or self.phone,
                         email=other.email or self.email, budget=other.budget or self.budget,
                         delivery=self.delivery or other.delivery)


def extract(text: str) -> Extracted:
    return Extracted(name=extract_name(text), phone=extract_phone(text), email=extract_email(text),
                     budget=extract_budget(text), delivery=wants_delivery(text))


def rub(v: int) -> str:
    return f"{v:,}".replace(",", " ") + " ₽"


def summary(category: str, data: Extracted, client: str, item: str, text: str) -> str:
    """Сводка для менеджера «как от ИИ»: кто, что хочет, какие данные уже есть, что уточнить."""
    who = data.name or client or "Покупатель"
    what = {
        "order": f"хочет купить «{item}»" if item else "хочет оформить заказ",
        "price": f"спрашивает цену / торгуется по «{item}»" if item else "спрашивает цену",
        "complaint": "недоволен и пишет жалобу" if not item else f"недоволен покупкой «{item}»",
        "spam": "похоже на спам или рассылку",
        "question": f"задаёт вопрос по «{item}»" if item else "задаёт вопрос",
    }[category]
    parts = [f"{who} {what}."]
    if data.budget:
        parts.append(f"Бюджет: до {rub(data.budget)}.")
    if data.delivery:
        parts.append("Нужна доставка.")
    if data.phone:
        parts.append(f"Телефон: {data.phone}.")
    if category != "spam":
        todo = []
        if not data.phone:
            todo.append("телефон")
        if category == "order" and not data.delivery:
            todo.append("способ получения")
        if todo:
            parts.append("Уточнить: " + ", ".join(todo) + ".")
    return " ".join(parts)
