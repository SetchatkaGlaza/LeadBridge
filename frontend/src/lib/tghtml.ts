/** Текст уведомления Telegram (HTML-разметка Bot API) -> безопасный HTML для предпросмотра.
 *  Сервер уже экранирует текст клиента; здесь оставляем только теги b, i, code и переносы строк. */
export function tgHtml(src: string): string {
  const parts = src.split(/(<\/?(?:b|i|code)>)/g);
  return parts
    .map((p) => (/^<\/?(?:b|i|code)>$/.test(p) ? p : p.replace(/</g, "&lt;").replace(/>/g, "&gt;")))
    .join("")
    .replace(/\n/g, "<br>");
}

/** 34 900 ₽ */
export function price(v: number): string {
  return `${new Intl.NumberFormat("ru-RU").format(v).replace(/\u00a0/g, " ")} ₽`;
}

/** Длительность для KPI: 5 с, 12 мин, 2 ч 5 мин */
export function duration(sec: number | null | undefined): string {
  if (sec === null || sec === undefined) return "-";
  if (sec < 60) return `${Math.max(1, Math.round(sec))} с`;
  if (sec < 3600) return `${Math.round(sec / 60)} мин`;
  const h = Math.floor(sec / 3600), m = Math.round((sec % 3600) / 60);
  return m ? `${h} ч ${m} мин` : `${h} ч`;
}
