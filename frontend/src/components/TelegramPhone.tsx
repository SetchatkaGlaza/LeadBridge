import { CornerUpLeft, Send, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { time } from "../lib/format";
import { tgHtml } from "../lib/tghtml";
import { LogoMark } from "./Logo";

const BTN = "flex-1 truncate rounded-xl bg-black/25 px-2 py-2 text-center text-[12.5px] font-semibold text-white backdrop-blur transition hover:bg-black/35";
type Btn = { text: string; callback_data?: string; url?: string };
type Feed = { id: number; dialog_id: number | null; direction: "in" | "out"; text: string; buttons: Btn[][]; delivered: boolean; created_at: string };

/** Как уведомления выглядят у менеджера в Telegram. Кнопки и ответы работают по-настоящему:
 *  уходят в тот же обработчик, что и настоящий бот. source=demo - публичное демо, admin - админка. */
export default function TelegramPhone({ source, height = "h-[640px]", onAction }: { source: "demo" | "admin"; height?: string; onAction?: () => void }) {
  const base = source === "demo" ? "/api/demo/feed" : "/api/admin/tg-feed";
  const [feed, setFeed] = useState<Feed[]>([]);
  const [reply, setReply] = useState<Feed | null>(null);
  const [text, setText] = useState("");
  const [pressed, setPressed] = useState<Record<string, string>>({});
  const [toast, setToast] = useState("");
  const box = useRef<HTMLDivElement>(null);
  const count = useRef(0);

  const load = useCallback(() => api<Feed[]>(base).then(setFeed).catch(() => {}), [base]);
  useEffect(() => {
    load();
    const t = setInterval(load, 1500);
    return () => clearInterval(t);
  }, [load]);
  useEffect(() => {
    // лента отдаёт последние 40 карточек: длина не меняется, поэтому следим за id последней
    const last = feed.length ? Number((feed[feed.length - 1] as { id: number }).id) : 0;
    if (last !== count.current) {
      count.current = last;
      box.current?.scrollTo({ top: box.current.scrollHeight, behavior: "smooth" });
    }
  }, [feed]);

  function flash(t: string) {
    setToast(t);
    setTimeout(() => setToast(""), 2200);
  }

  async function press(f: Feed, b: Btn) {
    if (!b.callback_data || !f.dialog_id) return;
    const [action] = b.callback_data.split(":");
    const r = await api<{ result: string }>(`${base}/action`, { method: "POST", json: { dialog_id: f.dialog_id, action } });
    setPressed((p) => ({ ...p, [f.id]: { d: "✅ Черновик отправлен", w: "🙋 В работе", s: "🚫 Спам" }[action] ?? "Готово" }));
    flash(r.result);
    load();
    onAction?.();
  }

  async function send() {
    if (!reply?.dialog_id || !text.trim()) return;
    await api(`${base}/action`, { method: "POST", json: { dialog_id: reply.dialog_id, text } });
    setText("");
    setReply(null);
    load();
    onAction?.();
  }

  const replyTo = (id: number | null) => feed.find((x) => x.direction === "out" && x.dialog_id === id);

  return (
    <div className={`relative mx-auto flex w-full max-w-[420px] flex-col overflow-hidden rounded-[34px] border-[10px] border-slate-900 bg-slate-900 shadow-[0_30px_80px_-30px_rgba(15,23,42,.6)] ${height}`}>
      <div className="flex items-center gap-3 bg-[#517da2] px-4 py-3 text-white">
        <LogoMark className="size-10" />
        <div className="min-w-0 flex-1">
          <div className="truncate text-[15px] font-bold">LeadBridge Bot</div>
          <div className="text-xs text-white/70">бот · заявки с Авито</div>
        </div>
      </div>
      <div ref={box} className="tg-bg scroll-thin min-h-0 flex-1 space-y-2 overflow-y-auto px-3 py-3">
        {feed.length === 0 && <div className="mx-auto mt-10 w-fit rounded-full bg-black/20 px-3 py-1 text-xs font-semibold text-white">Здесь появятся заявки</div>}
        {feed.map((f) => f.direction === "out" ? (
          <div key={f.id} className="group max-w-[92%]">
            <div className="relative rounded-2xl rounded-bl-md bg-white px-3 py-2 text-[13.5px] leading-[1.38] text-slate-900 shadow-sm">
              <div dangerouslySetInnerHTML={{ __html: tgHtml(f.text) }} />
              <div className="mt-1 flex items-center justify-end gap-2 text-[10.5px] text-slate-400">
                {f.dialog_id && <button onClick={() => setReply(f)} className="flex items-center gap-1 font-semibold text-[#3a8bcf] hover:underline"><CornerUpLeft className="size-3" /> Ответить</button>}
                {time(f.created_at)}
              </div>
            </div>
            {f.buttons?.length > 0 && (
              <div className="mt-1 space-y-1">
                {(pressed[f.id] ? [[{ text: pressed[f.id] }]] as Btn[][] : f.buttons).map((row, i) => (
                  <div key={i} className="flex gap-1">
                    {row.map((b, j) => b.url ? (
                      <a key={j} href={b.url} target="_blank" rel="noreferrer" className={BTN}>{b.text} ↗</a>
                    ) : (
                      <button key={j} onClick={() => press(f, b)} disabled={!b.callback_data} className={BTN}>{b.text}</button>
                    ))}
                  </div>
                ))}
              </div>
            )}
          </div>
        ) : (
          <div key={f.id} className="ml-auto max-w-[85%] rounded-2xl rounded-br-md bg-[#effdde] px-3 py-2 text-[13.5px] leading-[1.38] text-slate-900 shadow-sm">
            {replyTo(f.dialog_id) && <div className="mb-1 border-l-2 border-[#5fb04f] pl-2 text-[11.5px] text-[#4a9a3c]">Ответ клиенту</div>}
            <div className="whitespace-pre-wrap">{f.text}</div>
            <div className="mt-0.5 text-right text-[10.5px] text-[#5fb04f]">{time(f.created_at)} ✓✓</div>
          </div>
        ))}
      </div>
      {toast && <div className="absolute left-1/2 top-20 z-10 -translate-x-1/2 rounded-xl bg-black/75 px-3 py-2 text-xs font-semibold text-white">{toast}</div>}
      <div className="bg-white">
        {reply && (
          <div className="flex items-center gap-2 border-b border-slate-100 px-3 py-2">
            <CornerUpLeft className="size-4 flex-none text-[#3a8bcf]" />
            <div className="min-w-0 flex-1 border-l-2 border-[#3a8bcf] pl-2">
              <div className="text-xs font-bold text-[#3a8bcf]">Ответ клиенту в Авито</div>
              <div className="truncate text-xs text-slate-500" dangerouslySetInnerHTML={{ __html: tgHtml(reply.text.split("\n").slice(0, 3).join(" ")) }} />
            </div>
            <button onClick={() => setReply(null)}><X className="size-4 text-slate-400" /></button>
          </div>
        )}
        <form onSubmit={(e) => { e.preventDefault(); send(); }} className="flex items-center gap-2 px-3 py-2.5">
          <input value={text} onChange={(e) => setText(e.target.value)} disabled={!reply} placeholder={reply ? "Ответ клиенту…" : "Нажмите «Ответить» на заявке"} className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-slate-400" />
          <button disabled={!reply || !text.trim()} className="text-[#3a8bcf] disabled:text-slate-300"><Send className="size-5" /></button>
        </form>
      </div>
    </div>
  );
}
