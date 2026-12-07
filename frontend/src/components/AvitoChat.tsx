import { ArrowLeft, Check, CheckCheck, Code2, MessageSquarePlus, Send, Sparkles } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "../lib/api";
import { time } from "../lib/format";
import { price } from "../lib/tghtml";
import AvitoMark from "./AvitoMark";
import ItemArt from "./ItemArt";

type Item = { id: number; title: string; price: number; city: string; image: string };
type Chat = { id: string; item_id: number; buyer_name: string; updated_at: string; last: { text: string; mine: boolean } | null };
type Msg = { id: string; text: string; mine: boolean; created_at: string; webhook: string };
type Scenario = { key: string; label: string; buyer: string; text: string };
type State = { seller: { id: string; name: string }; items: Item[]; chats: Chat[]; webhook: boolean };

const ITEM_FOR: Record<string, number> = { order: 1, price: 3, question: 2, complaint: 4, spam: 5 };

/** Эмулятор мессенджера Авито со стороны покупателя. Каждое сообщение уходит в LeadBridge вебхуком v3. */
export default function AvitoChat({ compact = false, onSent }: { compact?: boolean; onSent?: () => void }) {
  const [st, setSt] = useState<State | null>(null);
  const [active, setActive] = useState<string>("");
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [typing, setTyping] = useState(false);
  const [scen, setScen] = useState<Scenario[]>([]);
  const [payload, setPayload] = useState<any>(null);
  const [showHook, setShowHook] = useState(false);
  const [newOpen, setNewOpen] = useState(false);
  const [mobileList, setMobileList] = useState(true);
  const box = useRef<HTMLDivElement>(null);
  const lastCount = useRef(0);

  const load = useCallback(async () => {
    const s = await api<State>("/api/emulator/state");
    setSt(s);
    return s;
  }, []);

  useEffect(() => {
    load().then((s) => { if (!compact && s.chats[0]) setActive(s.chats[0].id); }).catch(() => {});
    api<Scenario[]>("/api/emulator/scenarios").then(setScen).catch(() => {});
  }, [load, compact]);

  useEffect(() => {
    if (!active) { setMsgs([]); return; }
    let stop = false;
    const tick = async () => {
      try {
        const m = await api<Msg[]>(`/api/emulator/chats/${active}/messages`);
        if (stop) return;
        setMsgs(m);
        if (m.length && !m[m.length - 1].mine) setTyping(false);
      } catch { /* сервер перезапускается */ }
    };
    tick();
    const t = setInterval(() => {
      tick();
      load().then((s) => {
        // демо-данные сбросили или сервер перезапустили с новой базой - открыть свежий чат
        if (!stop && !s.chats.some((c) => c.id === active)) setActive(compact ? "" : s.chats[0]?.id ?? "");
      }).catch(() => {});
    }, 1500);
    return () => { stop = true; clearInterval(t); };
  }, [active, load, compact]);

  useEffect(() => {
    if (msgs.length !== lastCount.current) {
      lastCount.current = msgs.length;
      box.current?.scrollTo({ top: box.current.scrollHeight, behavior: "smooth" });
    }
  }, [msgs, typing]);

  const chat = st?.chats.find((c) => c.id === active);
  const item = useMemo(() => st?.items.find((i) => i.id === chat?.item_id), [st, chat]);

  async function send(t: string, chatId = active) {
    if (!t.trim() || !chatId) return;
    setBusy(true);
    try {
      const r = await api<{ payload: any }>(`/api/emulator/chats/${chatId}/messages`, { method: "POST", json: { text: t } });
      setPayload(r.payload);
      setText("");
      setTyping(true);
      setTimeout(() => setTyping(false), 6000);
      setMsgs(await api<Msg[]>(`/api/emulator/chats/${chatId}/messages`));
      onSent?.();
    } finally {
      setBusy(false);
    }
  }

  async function startChat(itemId: number, buyer: string, first?: string) {
    const r = await api<{ id: string }>("/api/emulator/chats", { method: "POST", json: { item_id: itemId, buyer_name: buyer } });
    await load();
    setActive(r.id);
    setMobileList(false);
    setNewOpen(false);
    if (first) await send(first, r.id);
  }

  async function runScenario(s: Scenario) {
    // в демо каждый сценарий - новый покупатель, как в жизни
    await startChat(ITEM_FOR[s.key] ?? 1, s.buyer, s.text);
  }

  if (!st) return <div className="grid h-full place-items-center text-sm text-slate-400">Загрузка эмулятора…</div>;

  return (
    <div className="flex h-full min-h-0 flex-col overflow-hidden bg-white">
      <div className="flex items-center justify-between gap-3 border-b border-slate-200 px-4 py-3">
        <AvitoMark />
        <div className="flex items-center gap-2 text-xs font-semibold text-slate-500">
          <span className={`size-2 rounded-full ${st.webhook ? "bg-emerald-500" : "bg-amber-500"}`} />
          {st.webhook ? "Вебхук подключён" : "Вебхук не подписан"}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 bg-slate-50 px-4 py-2.5">
        <span className="flex items-center gap-1.5 text-xs font-bold text-slate-500"><Sparkles className="size-3.5 text-amber-500" /> Написать как покупатель:</span>
        {scen.map((s) => (
          <button key={s.key} onClick={() => runScenario(s)} disabled={busy} className="rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-bold text-slate-700 transition hover:border-sky-400 hover:text-sky-600 disabled:opacity-50">
            {s.label}
          </button>
        ))}
      </div>

      <div className="flex min-h-0 flex-1">
        {/* список чатов */}
        <aside className={`${compact ? "hidden xl:flex" : mobileList ? "flex" : "hidden md:flex"} w-full flex-none flex-col border-r border-slate-200 md:w-[290px]`}>
          <div className="flex items-center justify-between px-4 pb-2 pt-4">
            <h2 className="text-[20px] font-extrabold">Сообщения</h2>
            <button onClick={() => setNewOpen((v) => !v)} className="grid size-9 place-items-center rounded-full bg-slate-100 text-slate-600 hover:bg-slate-200" title="Новый чат"><MessageSquarePlus className="size-4" /></button>
          </div>
          {newOpen && <NewChat items={st.items} onCreate={startChat} />}
          <div className="scroll-thin min-h-0 flex-1 overflow-y-auto">
            {st.chats.map((c) => {
              const it = st.items.find((i) => i.id === c.item_id);
              return (
                <button key={c.id} onClick={() => { setActive(c.id); setMobileList(false); }} className={`flex w-full items-center gap-3 px-4 py-3 text-left transition ${c.id === active ? "bg-sky-50" : "hover:bg-slate-50"}`}>
                  <ItemArt kind={it?.image ?? ""} className="size-12 flex-none" />
                  <span className="min-w-0 flex-1">
                    <span className="flex items-baseline justify-between gap-2">
                      <b className="truncate text-sm">{c.buyer_name}</b>
                      <span className="flex-none text-[11px] text-slate-400">{time(c.updated_at)}</span>
                    </span>
                    <span className="block truncate text-xs text-slate-500">{it?.title}</span>
                    <span className="block truncate text-xs text-slate-400">{c.last ? `${c.last.mine ? "Вы: " : ""}${c.last.text}` : "Нет сообщений"}</span>
                  </span>
                </button>
              );
            })}
          </div>
        </aside>

        {/* чат */}
        <section className={`${!compact && mobileList ? "hidden md:flex" : "flex"} min-w-0 flex-1 flex-col`}>
          {!chat || !item ? (
            <div className="grid flex-1 place-items-center p-8 text-center text-sm text-slate-400">
              <div>
                <MessageSquarePlus className="mx-auto mb-3 size-10 text-slate-300" />
                Нажмите сценарий сверху - покупатель напишет продавцу,<br />а LeadBridge получит вебхук и обработает заявку.
              </div>
            </div>
          ) : (
            <>
              <div className="flex items-center gap-3 border-b border-slate-200 px-4 py-3">
                {!compact && <button className="md:hidden" onClick={() => setMobileList(true)}><ArrowLeft className="size-5" /></button>}
                <ItemArt kind={item.image} className="size-11 flex-none" />
                <div className="min-w-0 flex-1">
                  <div className="truncate text-sm font-bold">{item.title}</div>
                  <div className="text-sm font-extrabold">{price(item.price)} <span className="ml-1 text-xs font-semibold text-slate-400">· {item.city} · продавец {st.seller.name}</span></div>
                </div>
                <button onClick={() => setShowHook((v) => !v)} className={`hidden items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-bold sm:flex ${showHook ? "bg-slate-900 text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200"}`} title="Что ушло в LeadBridge">
                  <Code2 className="size-3.5" /> Вебхук
                </button>
              </div>
              {showHook && (
                <pre className="scroll-thin max-h-48 overflow-auto border-b border-slate-800 bg-slate-950 p-3 text-[11px] leading-relaxed text-emerald-300">
                  {payload ? JSON.stringify(payload, null, 2) : "Отправьте сообщение - здесь появится JSON вебхука (Messenger API v3)"}
                </pre>
              )}
              <div ref={box} className="scroll-thin min-h-0 flex-1 space-y-2 overflow-y-auto bg-[#f7f8fa] px-4 py-4">
                {msgs.map((m) => (
                  <div key={m.id} className={`flex ${m.mine ? "justify-end" : "justify-start"}`}>
                    <div className={`max-w-[82%] whitespace-pre-wrap rounded-2xl px-3.5 py-2 text-[14px] leading-snug shadow-sm ${m.mine ? "rounded-br-md bg-[#d9f1ff]" : "rounded-bl-md bg-white"}`}>
                      {!m.mine && <div className="mb-0.5 text-[11px] font-bold text-sky-600">{st.seller.name}</div>}
                      {m.text}
                      <span className="ml-2 inline-flex translate-y-0.5 items-center gap-0.5 text-[10.5px] text-slate-400">
                        {time(m.created_at)}
                        {m.mine && (m.webhook === "sent" ? <CheckCheck className="size-3.5 text-sky-500" /> : <Check className="size-3.5" />)}
                      </span>
                    </div>
                  </div>
                ))}
                {typing && (
                  <div className="flex justify-start">
                    <div className="flex items-center gap-1 rounded-2xl rounded-bl-md bg-white px-4 py-3 shadow-sm">
                      {[0, 1, 2].map((i) => <span key={i} className="size-1.5 animate-bounce rounded-full bg-slate-400" style={{ animationDelay: `${i * 0.15}s` }} />)}
                    </div>
                  </div>
                )}
              </div>
              <form onSubmit={(e) => { e.preventDefault(); send(text); }} className="flex items-end gap-2 border-t border-slate-200 p-3">
                <textarea value={text} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(text); } }}
                  rows={1} placeholder={`Сообщение от имени «${chat.buyer_name}»`} className="max-h-32 min-h-[44px] flex-1 resize-none rounded-2xl border border-slate-200 bg-slate-50 px-4 py-2.5 text-sm outline-none focus:border-sky-400 focus:bg-white" />
                <button disabled={busy || !text.trim()} className="grid size-11 flex-none place-items-center rounded-full bg-[#00aaff] text-white transition hover:bg-[#0096e0] disabled:opacity-40"><Send className="size-4" /></button>
              </form>
            </>
          )}
        </section>
      </div>
    </div>
  );
}

function NewChat({ items, onCreate }: { items: Item[]; onCreate: (item: number, buyer: string) => void }) {
  const [item, setItem] = useState(items[0]?.id ?? 1);
  const [name, setName] = useState("Мария");
  return (
    <div className="mx-4 mb-3 space-y-2 rounded-2xl border border-slate-200 bg-slate-50 p-3">
      <select value={item} onChange={(e) => setItem(Number(e.target.value))} className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm">
        {items.map((i) => <option key={i.id} value={i.id}>{i.title}</option>)}
      </select>
      <div className="flex gap-2">
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Имя покупателя" className="min-w-0 flex-1 rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm" />
        <button onClick={() => name.trim() && onCreate(item, name.trim())} className="rounded-xl bg-[#00aaff] px-3 text-sm font-bold text-white">Начать</button>
      </div>
    </div>
  );
}
