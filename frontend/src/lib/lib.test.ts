import { describe, expect, it } from "vitest";
import { ago, plural } from "./format";
import { duration, price, tgHtml } from "./tghtml";

describe("tgHtml", () => {
  it("оставляет только b, i, code", () => {
    expect(tgHtml("<b>Заявка</b>\n<i>черновик</i>")).toBe("<b>Заявка</b><br><i>черновик</i>");
  });
  it("не пропускает чужие теги", () => {
    expect(tgHtml('<img src=x onerror="alert(1)"><b>ok</b>')).toBe('&lt;img src=x onerror="alert(1)"&gt;<b>ok</b>');
  });
  it("не трогает уже экранированный текст клиента", () => {
    expect(tgHtml("«&lt;script&gt;»")).toBe("«&lt;script&gt;»");
  });
});

describe("форматирование", () => {
  it("цена", () => expect(price(34900)).toBe("34 900 ₽"));
  it("длительность", () => {
    expect(duration(5)).toBe("5 с");
    expect(duration(600)).toBe("10 мин");
    expect(duration(7500)).toBe("2 ч 5 мин");
    expect(duration(null)).toBe("-");
  });
  it("склонения и время", () => {
    expect(plural(21, "заявка", "заявки", "заявок")).toBe("заявка");
    expect(plural(12, "заявка", "заявки", "заявок")).toBe("заявок");
    expect(ago(new Date(Date.now() - 5 * 60000).toISOString())).toBe("5 мин назад");
  });
});
