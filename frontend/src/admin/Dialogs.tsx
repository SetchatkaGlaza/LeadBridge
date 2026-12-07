import { AlertTriangle, ArrowLeft, Bot, Building2, Check, CheckCheck, Clock, ExternalLink, Loader2, Search, Send, Sparkles, Truck, UserRound, Wand2 } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api } from "../lib/api";
import { ago, dateTime, time } from "../lib/format";
import { price } from "../lib/tghtml";
import { useSystem } from "./Layout";
import { CATS, Card, CatPill, Empty, PageHead, STATUS, StatusPill, useToast } from "./ui";

type Row = { id: number; client_name: string; item_title: string; item_price: number; category: string; confidence: number; unread: number; last_text: string; last_at: string; phone: string; status: string; crm_id: string };
type Msg = { id: number; direction: string; author: string; via: string; text: string; status: string; created_at: string };
type Full = Row & {
  item_url: string; draft: string; summary: string; messages: Msg[];
  lead: null | { id: number; title: string; name: string; phone: string; email: string; budget: number; status: string; crm_id: string; crm_url: string; crm_error: string };
  extracted: { name: string; phone: string; email: string; budget: number; delivery: boolean };
  events: { id: number; source: string; level: string; text: string; created_at: string }[];
};

const FILTERS = [{ v: "", l: "Все" }, { v: "order", l: "Заказы" }, { v: "price", l: "Цена" }, { v: "question", l: "Вопросы" }, { v: "complaint", l: "Жалобы" }, { v: "spam", l: "Спам" }];
const VIA: Record<string, string> = { auto: "автоответ", telegram: "из Telegram", admin: "из админки", avito: "из приложения Авито" };

export default function Dialogs() {
  const { id } = useParams();
  const nav = useNavigate();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [cat, setCat] = useState("");
  const [q, setQ] = useState("");
  const load = useCallback(() => {
    const p = new URLSearchParams({ category: cat, q });
    api<Row[]>(`/api/admin/dialogs?${p}`).then(setRows).catch(() => {});
  }, [cat, q]);
  useEffect(() => {
    load();
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, [load]);
  useEffect(() => {
    if (!id && rows?.length && window.innerWidth >= 1024) nav(`/admin/dialogs/${rows[0].id}`, { replace: true });
  }, [id, rows, nav]);

  return (
    <>
      <PageHead title="Диалоги" sub="Все чаты с Авито: тип обращения, данные клиента, ответы бота и менеджера" />
      <div className="grid gap-4 lg:grid-cols-[340px_minmax(0,1fr)]">
        <Card className={`${id ? "hidden lg:flex" : "flex"} h-[calc(100vh-170px)] min-h-[560px] flex-col overflow-hidden`}>
          <div className="space-y-3 border-b border-line p-3">
            <div className="flex items-center gap-2 rounded-xl border border-line px-3"><Search className="size-4 text-slate-400" /><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Имя, телефон, товар" className="w-full bg-transparent py-2.5 text-sm outline-none" /></div>
            <div className="no-scrollbar flex gap-1.5 overflow-x-auto">
              {FILTERS.map((f) => <button key={f.v} onClick={() => setCat(f.v)} className={`flex-none rounded-full px-3 py-1.5 text-xs font-bold transition ${cat === f.v ? "bg-ink text-white" : "bg-slate-100 text-muted hover:text-ink"}`}>{f.l}</button>)}
            </div>
          </div>
          <div className="scroll-thin min-h-0 flex-1 overflow-y-auto">
            {rows === null && <div className="space-y-2 p-3">{[0, 1, 2, 3].map((i) => <div key={i} className="skeleton h-16" />)}</div>}
            {rows?.length === 0 && <div className="p-6 text-center text-sm text-muted">Ничего не найдено</div>}
            {rows?.map((r) => (
              <Link key={r.id} to={`/admin/dialogs/${r.id}`} className={`flex gap-3 border-b border-line/70 px-3 py-3 transition ${String(r.id) === id ? "bg-brand-soft" : "hover:bg-slate-50"}`}>
                <span className="relative grid size-10 flex-none place-items-center rounded-full text-sm font-extrabold text-white" style={{ background: CATS[r.category]?.color ?? "#94a3b8" }}>
                  {r.client_name[0]}
                  {r.unread > 0 && <span className="absolute -right-0.5 -top-0.5 grid size-4 place-items-center rounded-full bg-brand text-[9px] ring-2 ring-white">{r.unread}</span>}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="flex items-baseline justify-between gap-2"><b className={`truncate text-sm ${r.unread ? "" : "font-bold"}`}>{r.client_name}</b><span className="flex-none text-[11px] text-slate-400">{ago(r.last_at)}</span></span>
                  <span className="block truncate text-xs text-muted">{r.item_title || "Объявление"}</span>
                  <span className="mt-1 flex items-center gap-1.5"><CatPill c={r.category} />{r.phone && <span className="truncate text-[11px] font-semibold text-slate-500">{r.phone}</span>}</span>
                </span>
              </Link>
            ))}
          </div>
        </Card>
        {id ? <DialogView key={id} id={Number(id)} onChanged={load} /> : <Card className="hidden h-[calc(100vh-170px)] place-items-center text-sm text-muted lg:grid">Выберите диалог</Card>}
      </div>
    </>
  );
}

function DialogView({ id, onChanged }: { id: number; onChanged: () => void }) {
  const toast = useToast();
  const { refresh } = useSystem();
  const [d, setD] = useState<Full | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const n = useRef(0);
  const load = useCallback(() => api<Full>(`/api/admin/dialogs/${id}`).then(setD).catch(() => {}), [id]);
  useEffect(() => {
    load().then(refresh);
    const t = setInterval(load, 2500);
    return () => clearInterval(t);
  }, [load, refresh]);
  useEffect(() => {
    if (d && d.messages.length !== n.current) {
      n.current = d.messages.length;
      setTimeout(() => box.current?.scrollTo({ top: box.current.scrollHeight }), 30);
    }
  }, [d]);

  async function send() {
    if (!text.trim()) return;
    setBusy(true);
    try {
      await api(`/api/admin/dialogs/${id}/reply`, { method: "POST", json: { text } });
      setText("");
      toast("Ответ отправлен в Авито");
      load();
      onChanged();
    } catch (e: any) {
      toast(e.message, "err");
    } finally {
      setBusy(false);
    }
  }
  async function setCategory(c: string) {
    await api(`/api/admin/dialogs/${id}/category`, { method: "POST", json: { category: c } });
    toast(`Тип: ${CATS[c].label}. Черновик обновлён`);
    load();
    onChanged();
  }
  async function setStatus(s: string) {
    await api(`/api/admin/dialogs/${id}/status`, { method: "POST", json: { status: s } });
    toast(`Статус: ${STATUS[s].label}. Обновим и в CRM`);
    load();
    onChanged();
  }

  if (!d) return <Card className="grid h-[calc(100vh-170px)] place-items-center"><Loader2 className="size-6 animate-spin text-slate-300" /></Card>;
  const lead = d.lead;

  return (
    <div className="grid min-w-0 gap-4 xl:grid-cols-[minmax(0,1fr)_330px]">
      <Card className="flex h-[calc(100vh-170px)] min-h-[560px] min-w-0 flex-col overflow-hidden">
        <div className="flex items-center gap-3 border-b border-line px-4 py-3">
          <Link to="/admin/dialogs" className="lg:hidden"><ArrowLeft className="size-5" /></Link>
          <div className="min-w-0 flex-1">
            <div className="truncate font-extrabold">{d.client_name}</div>
            <div className="truncate text-xs text-muted">{d.item_title}{d.item_price ? ` · ${price(d.item_price)}` : ""}</div>
          </div>
          {d.item_url && <a href={d.item_url} target="_blank" rel="noreferrer" className="hidden items-center gap-1.5 rounded-lg bg-slate-100 px-2.5 py-1.5 text-xs font-bold text-muted hover:text-ink sm:flex"><ExternalLink className="size-3.5" /> Объявление</a>}
        </div>
        <div ref={box} className="scroll-thin min-h-0 flex-1 space-y-3 overflow-y-auto bg-[#f7f8fb] p-4">
          {d.messages.map((m) => {
            const out = m.direction === "out";
            return (
              <div key={m.id} className={`flex ${out ? "justify-end" : "justify-start"}`}>
                <div className="max-w-[80%]">
                  <div className={`mb-1 flex items-center gap-1.5 text-[11px] font-bold ${out ? "justify-end" : ""} ${m.author === "bot" ? "text-violet-600" : m.author === "manager" ? "text-emerald-600" : "text-slate-500"}`}>
                    {m.author === "bot" ? <Bot className="size-3.5" /> : m.author === "manager" ? <UserRound className="size-3.5" /> : null}
                    {m.author === "client" ? d.client_name : m.author === "bot" ? "LeadBridge" : "Менеджер"}
                    {out && VIA[m.via] && <span className="font-semibold text-slate-400">· {VIA[m.via]}</span>}
                  </div>
                  <div className={`whitespace-pre-wrap rounded-2xl px-3.5 py-2.5 text-[14px] leading-snug shadow-sm ${out ? (m.author === "bot" ? "rounded-br-md bg-violet-50 ring-1 ring-violet-100" : "rounded-br-md bg-emerald-50 ring-1 ring-emerald-100") : "rounded-bl-md bg-white"}`}>
                    {m.text}
                  </div>
                  <div className={`mt-1 flex items-center gap-1 text-[10.5px] text-slate-400 ${out ? "justify-end" : ""}`}>
                    {time(m.created_at)}
                    {out && (m.status === "ok" ? <CheckCheck className="size-3.5 text-sky-500" /> : m.status === "failed" ? <span className="font-bold text-red-500">не доставлено</span> : <Clock className="size-3" />)}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
        <div className="border-t border-line p-3">
          {d.draft && (
            <button onClick={() => setText(d.draft)} className="mb-2 flex w-full items-start gap-2 rounded-xl bg-violet-50 px-3 py-2 text-left text-xs text-violet-800 ring-1 ring-violet-100 transition hover:bg-violet-100">
              <Wand2 className="mt-0.5 size-3.5 flex-none" /><span><b>Черновик ответа</b> - нажмите, чтобы вставить: <span className="text-violet-700/80">{d.draft.slice(0, 140)}{d.draft.length > 140 ? "…" : ""}</span></span>
            </button>
          )}
          <form onSubmit={(e) => { e.preventDefault(); send(); }} className="flex items-end gap-2">
            <textarea value={text} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) send(); }} rows={2} placeholder="Ответ клиенту в Авито (Ctrl+Enter - отправить)" className="min-h-[52px] flex-1 resize-none rounded-xl border border-line px-3 py-2.5 text-sm outline-none focus:border-brand focus:ring-4 focus:ring-brand/10" />
            <button disabled={busy || !text.trim()} className="grid size-[52px] flex-none place-items-center rounded-xl bg-ink text-white disabled:opacity-40">{busy ? <Loader2 className="size-4 animate-spin" /> : <Send className="size-4" />}</button>
          </form>
        </div>
      </Card>

      <div className="scroll-thin space-y-4 xl:h-[calc(100vh-170px)] xl:overflow-y-auto">
        <Card className="p-4">
          <div className="mb-2 flex items-center gap-2 text-xs font-extrabold uppercase tracking-wider text-muted"><Sparkles className="size-3.5 text-violet-500" /> Разбор сообщения</div>
          <p className="text-sm leading-relaxed">{d.summary}</p>
          <div className="mt-3 flex flex-wrap gap-1.5">
            {Object.keys(CATS).map((c) => (
              <button key={c} onClick={() => c !== d.category && setCategory(c)} className={`rounded-full px-2.5 py-1 text-xs font-bold transition ${c === d.category ? CATS[c].cls + " ring-2 ring-current/20" : "bg-slate-50 text-slate-400 hover:text-ink"}`}>
                {CATS[c].label}{c === d.category && ` ${Math.round(d.confidence * 100)}%`}
              </button>
            ))}
          </div>
          <div className="mt-3 space-y-1.5 border-t border-line pt-3 text-sm">
            <Fact label="Имя" v={d.extracted.name || d.client_name} />
            <Fact label="Телефон" v={d.extracted.phone} />
            <Fact label="E-mail" v={d.extracted.email} />
            <Fact label="Бюджет" v={d.extracted.budget ? `до ${price(d.extracted.budget)}` : ""} />
            {d.extracted.delivery && <div className="flex items-center gap-2 text-xs font-bold text-emerald-700"><Truck className="size-3.5" /> Нужна доставка</div>}
          </div>
        </Card>

        {lead && (
          <Card className="p-4">
            <div className="mb-2 flex items-center justify-between"><span className="text-xs font-extrabold uppercase tracking-wider text-muted">Заявка #{lead.id}</span><StatusPill s={lead.status} /></div>
            <div className="grid grid-cols-2 gap-1.5">
              {["new", "work", "won", "lost"].map((s) => (
                <button key={s} onClick={() => s !== lead.status && setStatus(s)} className={`rounded-lg px-2 py-1.5 text-xs font-bold transition ${s === lead.status ? STATUS[s].cls : "bg-slate-50 text-slate-500 hover:text-ink"}`}>{STATUS[s].label}</button>
              ))}
            </div>
            <div className="mt-3 rounded-xl bg-slate-50 p-3 text-sm">
              <div className="flex items-center gap-2 font-bold"><Building2 className="size-4 text-cyan-600" /> Битрикс24</div>
              {lead.crm_id ? (
                <a href={lead.crm_url} target="_blank" rel="noreferrer" className="mt-1 flex items-center gap-1 text-sm font-bold text-brand">Лид #{lead.crm_id} <ExternalLink className="size-3.5" /></a>
              ) : lead.status === "spam" ? (
                <div className="mt-1 text-xs text-muted">Спам не передаётся в CRM</div>
              ) : lead.crm_error ? (
                <div className="mt-1 flex gap-1.5 text-xs font-semibold text-red-600"><AlertTriangle className="size-3.5 flex-none" />{lead.crm_error}</div>
              ) : (
                <div className="mt-1 flex items-center gap-1.5 text-xs text-muted"><Loader2 className="size-3 animate-spin" /> Отправляем…</div>
              )}
            </div>
          </Card>
        )}

        <Card className="p-4">
          <div className="mb-2 text-xs font-extrabold uppercase tracking-wider text-muted">Что происходило</div>
          <div className="space-y-2.5">
            {d.events.length === 0 && <Empty>Событий нет</Empty>}
            {d.events.map((e) => (
              <div key={e.id} className="flex gap-2.5 text-[13px]">
                <span className={`mt-1.5 size-2 flex-none rounded-full ${e.level === "error" ? "bg-red-500" : e.level === "warn" ? "bg-amber-500" : e.level === "ok" ? "bg-emerald-500" : "bg-slate-300"}`} />
                <div className="min-w-0"><div className="leading-snug">{e.text}</div><div className="text-[11px] text-slate-400">{SRC[e.source] ?? e.source} · {dateTime(e.created_at)}</div></div>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}

const SRC: Record<string, string> = { avito: "Авито", bitrix: "Битрикс24", telegram: "Telegram", system: "LeadBridge" };

function Fact({ label, v }: { label: string; v: string }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <span className="text-muted">{label}</span>
      {v ? <span className="flex items-center gap-1 truncate font-bold"><Check className="size-3.5 flex-none text-emerald-500" />{v}</span> : <span className="text-xs text-slate-400">не указан</span>}
    </div>
  );
}
