import { Bell, Building2, ChevronRight, Filter, Phone, Search, Settings, Users, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api, auth } from "../lib/api";
import { dateTime } from "../lib/format";
import { price } from "../lib/tghtml";

type Lead = {
  id: number; title: string; name: string; phones: string[]; status: string; source: string; source_description: string;
  amount: number; comments_html: string; created: string; modified: string; timeline: { id: number; text: string; created: string }[];
};

const COLS = [
  { id: "NEW", title: "Не обработан", color: "#39a8ef" },
  { id: "IN_PROCESS", title: "В работе", color: "#ffa900" },
  { id: "PROCESSED", title: "Обработан", color: "#9dcf00" },
  { id: "JUNK", title: "Некачественный лид", color: "#ff5752" },
];

/** Безопасный HTML поля COMMENTS: только <b> и <br>. */
function commentHtml(s: string) {
  return s.replace(/<(?!\/?b>|br>)/g, "&lt;");
}

/** Эмулятор Битрикс24: канбан лидов, созданных LeadBridge через REST-вебхук. */
export default function Bitrix() {
  const { id } = useParams();
  const nav = useNavigate();
  const [leads, setLeads] = useState<Lead[] | null>(null);
  const [q, setQ] = useState("");
  const [err, setErr] = useState("");

  useEffect(() => {
    const load = () =>
      api<Lead[]>("/api/demo/bitrix")
        .catch(() => (auth.get() ? api<Lead[]>("/api/admin/emu-bitrix/leads") : Promise.reject(new Error("closed"))))
        .then((x) => { setLeads(x); setErr(""); })
        .catch(() => setErr("Эмулятор CRM доступен в режиме демо или после входа в админку."));
    load();
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, []);

  const shown = useMemo(() => (leads ?? []).filter((l) => !q || `${l.title} ${l.name} ${l.phones.join(" ")}`.toLowerCase().includes(q.toLowerCase())), [leads, q]);
  const open = leads?.find((l) => String(l.id) === id);

  return (
    <div className="flex min-h-screen bg-[#eef2f4] text-[#333]">
      <aside className="hidden w-[64px] flex-none flex-col items-center gap-5 bg-[#0e2c47] py-4 text-white/70 md:flex">
        <div className="grid size-10 place-items-center rounded-xl bg-[#2fc6f6] text-sm font-extrabold text-white">24</div>
        <Users className="size-5" /><Building2 className="size-5 text-white" /><Bell className="size-5" /><Settings className="mt-auto size-5" />
      </aside>
      <div className="min-w-0 flex-1">
        <header className="flex items-center gap-4 bg-gradient-to-r from-[#0e5a8a] to-[#2b8fc7] px-5 py-3 text-white">
          <b className="text-[18px]">Битрикс<span className="text-[#2fc6f6]">24</span></b>
          <span className="rounded-md bg-white/15 px-2 py-0.5 text-[11px] font-bold uppercase tracking-wider">эмулятор</span>
          <div className="ml-auto hidden items-center gap-2 rounded-full bg-white/15 px-3 py-1.5 text-sm sm:flex"><Search className="size-4" /><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Поиск лида" className="w-48 bg-transparent outline-none placeholder:text-white/60" /></div>
        </header>
        <div className="flex flex-wrap items-center gap-3 px-5 py-4">
          <h1 className="text-[24px] font-light">Лиды</h1>
          <span className="flex items-center gap-1.5 rounded-full bg-white px-3 py-1.5 text-xs font-semibold text-slate-500 shadow-sm"><Filter className="size-3.5" /> Источник: Авито · LeadBridge</span>
          <span className="text-xs text-slate-400">{leads ? `${leads.length} лидов` : ""}</span>
          <Link to="/demo" className="ml-auto text-xs font-bold text-[#2067b0] hover:underline">← к демо</Link>
        </div>
        {err && <div className="mx-5 rounded-xl bg-white p-6 text-sm text-slate-500">{err}</div>}
        <div className="scroll-thin flex gap-3 overflow-x-auto px-5 pb-8">
          {COLS.map((c) => {
            const items = shown.filter((l) => l.status === c.id);
            const sum = items.reduce((a, l) => a + (Number(l.amount) || 0), 0);
            return (
              <div key={c.id} className="w-[290px] flex-none">
                <div className="relative mb-2 rounded-md px-3 py-2 text-[13px] font-bold text-white" style={{ background: c.color }}>
                  {c.title} <span className="font-normal opacity-80">({items.length})</span>
                </div>
                <div className="mb-2 text-center text-[12px] text-slate-500">{price(sum)}</div>
                <div className="space-y-2">
                  {items.map((l) => (
                    <button key={l.id} onClick={() => nav(`/bitrix/lead/${l.id}`)} className="block w-full rounded-md border-l-[3px] bg-white p-3 text-left shadow-sm transition hover:shadow-md" style={{ borderColor: c.color }}>
                      <div className="text-[13px] font-semibold text-[#2067b0]">{l.title}</div>
                      <div className="mt-1 text-[13px] font-bold">{l.amount ? price(Number(l.amount)) : ""}</div>
                      <div className="mt-1.5 flex items-center gap-1.5 text-[12px] text-slate-500">{l.name}{l.phones[0] && <><Phone className="ml-1 size-3" />{l.phones[l.phones.length - 1]}</>}</div>
                      <div className="mt-1.5 flex items-center justify-between text-[11px] text-slate-400"><span>{l.source_description || l.source}</span><span>{l.created ? dateTime(l.created) : ""}</span></div>
                    </button>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {open && (
        <div className="fixed inset-0 z-40 flex justify-end bg-black/30" onMouseDown={(e) => e.target === e.currentTarget && nav("/bitrix")}>
          <div className="scroll-thin h-full w-full max-w-[860px] overflow-y-auto bg-[#eef2f4] shadow-2xl">
            <div className="flex items-center gap-3 bg-white px-6 py-4">
              <div className="min-w-0 flex-1">
                <div className="text-xs text-slate-400">Лид #{open.id}</div>
                <h2 className="truncate text-[20px] font-light">{open.title}</h2>
              </div>
              <button onClick={() => nav("/bitrix")} className="grid size-9 place-items-center rounded-full bg-slate-100"><X className="size-4" /></button>
            </div>
            <div className="flex gap-1 px-6 py-3">
              {COLS.map((c) => <div key={c.id} className="h-7 flex-1 rounded-sm px-2 text-[11px] font-bold leading-7 text-white" style={{ background: COLS.findIndex((x) => x.id === open.status) >= COLS.indexOf(c) ? c.color : "#c9d1d6" }}>{c.title}</div>)}
            </div>
            <div className="grid gap-4 px-6 pb-8 md:grid-cols-[300px_1fr]">
              <div className="rounded-md bg-white p-4 text-[13px] shadow-sm">
                <div className="mb-3 text-xs font-bold uppercase tracking-wider text-slate-400">О лиде</div>
                {[["Имя", open.name], ["Телефон", open.phones.join(", ")], ["Сумма", open.amount ? price(Number(open.amount)) : "-"], ["Источник", open.source], ["Описание источника", open.source_description], ["Создан", open.created ? dateTime(open.created) : ""]].map(([k, v]) => (
                  <div key={k} className="border-b border-slate-100 py-2 last:border-0"><div className="text-[11px] text-slate-400">{k}</div><div className="font-semibold">{v || "-"}</div></div>
                ))}
              </div>
              <div className="space-y-3">
                <div className="rounded-md bg-white p-4 text-[13px] leading-relaxed shadow-sm">
                  <div className="mb-2 text-xs font-bold uppercase tracking-wider text-slate-400">Комментарий</div>
                  <div className="b24-comment" dangerouslySetInnerHTML={{ __html: commentHtml(open.comments_html) }} />
                </div>
                <div className="text-xs font-bold uppercase tracking-wider text-slate-400">Таймлайн</div>
                {[...open.timeline].reverse().map((t) => (
                  <div key={t.id} className="flex gap-3">
                    <ChevronRight className="mt-3 size-4 flex-none text-[#2fc6f6]" />
                    <div className="flex-1 rounded-md bg-white p-3 text-[13px] shadow-sm">
                      <div className="mb-1 text-[11px] text-slate-400">Комментарий · {dateTime(t.created)} · LeadBridge</div>
                      <div className="whitespace-pre-wrap">{t.text}</div>
                    </div>
                  </div>
                ))}
                {open.timeline.length === 0 && <div className="text-xs text-slate-400">Новых сообщений после создания лида пока нет.</div>}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
