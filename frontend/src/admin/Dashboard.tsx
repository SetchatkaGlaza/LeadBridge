import { ArrowRight, Bot, Building2, Clock, Inbox, MessagesSquare, Phone, ShieldOff, UserRound } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../lib/api";
import { ago, dateShort, delta, num, plural } from "../lib/format";
import { duration } from "../lib/tghtml";
import { CATS, Card, CatPill, Kpi, PageHead, Segmented, STATUS } from "./ui";

const tip = { borderRadius: 14, border: "1px solid #e7e9f0", fontSize: 13 };
const ORDER = ["order", "price", "question", "complaint", "spam"];

export default function Dashboard() {
  const [days, setDays] = useState(14);
  const [d, setD] = useState<any>(null);
  useEffect(() => {
    const load = () => api(`/api/admin/stats?days=${days}`).then(setD);
    load();
    const t = setInterval(load, 8000);
    return () => clearInterval(t);
  }, [days]);
  if (!d) return <div className="grid gap-4 sm:grid-cols-4">{[0, 1, 2, 3].map((i) => <div key={i} className="skeleton h-28" />)}</div>;
  const k = d.kpi, p = d.prev;
  const pct = (a: number, b: number) => (b ? Math.round((a / b) * 100) : 0);
  const cats = d.by_category.filter((c: any) => c.value > 0).sort((a: any, b: any) => ORDER.indexOf(a.key) - ORDER.indexOf(b.key));
  const total = d.by_category.reduce((a: number, c: any) => a + c.value, 0);
  const funnel = ["new", "work", "won", "lost"].map((s) => ({ s, n: d.statuses[s] ?? 0 }));
  const fmax = Math.max(1, ...funnel.map((f) => f.n));

  return (
    <>
      <PageHead title="Сводка" sub={`Обращения с Авито за ${days} ${plural(days, "день", "дня", "дней")}: разбор, автоответы, CRM и скорость реакции`}>
        <Segmented value={days} onChange={setDays} items={[{ value: 7, label: "7 дней" }, { value: 14, label: "14 дней" }, { value: 30, label: "30 дней" }]} />
      </PageHead>

      <div className="stagger grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
        <Kpi icon={MessagesSquare} label="Обращений" value={num(k.dialogs)} sub={`${k.leads} заявок без спама`} tone="text-sky-600 bg-sky-50" d={delta(k.dialogs, p.dialogs)} />
        <Kpi icon={Bot} label="Первый ответ" value={duration(k.reply_sec)} sub={`автоответ в ${pct(k.auto, k.leads)}% чатов`} tone="text-violet-600 bg-violet-50" />
        <Kpi icon={UserRound} label="Ответ менеджера" value={duration(k.manager_sec)} sub="в среднем от первого сообщения" tone="text-amber-600 bg-amber-50" />
        <Kpi icon={Building2} label="Лидов в Битрикс24" value={num(k.crm)} sub={`${pct(k.crm, k.leads)}% заявок`} tone="text-cyan-600 bg-cyan-50" d={delta(k.crm, p.crm)} />
        <Kpi icon={Phone} label="С телефоном" value={`${pct(k.phones, k.leads)}%`} sub={`${k.phones} из ${k.leads} заявок`} tone="text-emerald-600 bg-emerald-50" />
        <Kpi icon={ShieldOff} label="Спам отсеян" value={num(k.spam)} sub="не попал в CRM и Telegram" tone="text-slate-600 bg-slate-100" />
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)]">
        <Card className="min-w-0 p-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-extrabold">Обращения по дням и типам</h3>
            <div className="flex flex-wrap gap-3 text-xs font-bold text-muted">
              {ORDER.map((c) => <span key={c} className="flex items-center gap-1.5"><span className="size-2.5 rounded-sm" style={{ background: CATS[c].color }} />{CATS[c].label}</span>)}
            </div>
          </div>
          <div className="h-[280px] sm:h-[320px]">
            <ResponsiveContainer>
              <BarChart data={d.by_day} margin={{ left: -18, right: 4, top: 6 }}>
                <CartesianGrid stroke="#eef0f4" vertical={false} />
                <XAxis dataKey="date" tickFormatter={(v) => dateShort(v)} tick={{ fontSize: 11, fill: "#94a3b8" }} axisLine={false} tickLine={false} minTickGap={16} />
                <YAxis tick={{ fontSize: 11, fill: "#94a3b8" }} axisLine={false} tickLine={false} allowDecimals={false} />
                <Tooltip labelFormatter={(v) => dateShort(String(v))} formatter={(v: any, n: any) => [v, CATS[n]?.label ?? n]} contentStyle={tip} cursor={{ fill: "#f1f5f9" }} />
                {ORDER.map((c, i) => <Bar key={c} dataKey={c} stackId="a" fill={CATS[c].color} radius={i === ORDER.length - 1 ? [4, 4, 0, 0] : 0} barSize={18} />)}
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card className="min-w-0 p-5">
          <h3 className="font-extrabold">Типы обращений</h3>
          <p className="text-xs text-muted">Определены правилами без нейросети</p>
          <div className="flex items-center gap-3">
            <div className="relative h-[180px] w-[180px] flex-none">
              <ResponsiveContainer>
                <PieChart>
                  <Pie data={cats} dataKey="value" nameKey="label" innerRadius={54} outerRadius={84} paddingAngle={2} stroke="none">
                    {cats.map((c: any) => <Cell key={c.key} fill={CATS[c.key].color} />)}
                  </Pie>
                  <Tooltip contentStyle={tip} />
                </PieChart>
              </ResponsiveContainer>
              <div className="pointer-events-none absolute inset-0 grid place-items-center text-center"><div><div className="text-[28px] font-extrabold tnum">{total}</div><div className="text-xs text-muted">обращений</div></div></div>
            </div>
            <div className="min-w-0 flex-1 space-y-2">
              {cats.map((c: any) => (
                <div key={c.key} className="flex items-center gap-2 text-sm">
                  <span className="size-2.5 flex-none rounded-full" style={{ background: CATS[c.key].color }} />
                  <span className="flex-1 truncate font-semibold">{c.label}</span>
                  <b className="tnum">{c.value}</b><span className="w-8 text-right text-xs text-muted tnum">{pct(c.value, total)}%</span>
                </div>
              ))}
            </div>
          </div>
        </Card>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card className="min-w-0 p-5">
          <h3 className="mb-1 font-extrabold">Когда пишут покупатели</h3>
          <p className="mb-2 text-xs text-muted">Обращения по часам - видно, нужен ли автоответ ночью</p>
          <div className="h-[180px]">
            <ResponsiveContainer>
              <BarChart data={d.by_hour.map((n: number, h: number) => ({ h, n }))} margin={{ left: -26, right: 0, top: 4 }}>
                <XAxis dataKey="h" tick={{ fontSize: 10, fill: "#94a3b8" }} axisLine={false} tickLine={false} interval={3} tickFormatter={(h) => `${h}:00`} />
                <YAxis tick={{ fontSize: 10, fill: "#94a3b8" }} axisLine={false} tickLine={false} allowDecimals={false} />
                <Tooltip formatter={(v: any) => [v, "Обращений"]} labelFormatter={(h) => `${h}:00-${h}:59`} contentStyle={tip} cursor={{ fill: "#f1f5f9" }} />
                <Bar dataKey="n" radius={[3, 3, 0, 0]}>
                  {d.by_hour.map((_: number, h: number) => <Cell key={h} fill={h >= 9 && h < 20 ? "#6366f1" : "#c4b5fd"} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card className="min-w-0 p-5">
          <h3 className="mb-3 font-extrabold">Воронка заявок</h3>
          <div className="space-y-3">
            {funnel.map((f) => (
              <div key={f.s}>
                <div className="mb-1 flex justify-between text-sm"><span className="font-semibold">{STATUS[f.s].label}</span><b className="tnum">{f.n}</b></div>
                <div className="h-2.5 overflow-hidden rounded-full bg-slate-100"><div className={`h-full rounded-full ${STATUS[f.s].dot}`} style={{ width: `${(f.n / fmax) * 100}%` }} /></div>
              </div>
            ))}
          </div>
          <Link to="/admin/leads" className="mt-4 flex items-center gap-1 text-sm font-bold text-brand">Все заявки <ArrowRight className="size-4" /></Link>
        </Card>
        <Card className="min-w-0 p-5">
          <div className="mb-2 flex items-center justify-between"><h3 className="font-extrabold">Последние диалоги</h3><Link to="/admin/dialogs" className="flex items-center gap-1 text-sm font-bold text-brand">Все <ArrowRight className="size-4" /></Link></div>
          <div className="divide-y divide-line">
            {d.recent.map((r: any) => (
              <Link key={r.id} to={`/admin/dialogs/${r.id}`} className="flex items-center gap-3 py-2.5">
                <span className="relative grid size-9 flex-none place-items-center rounded-full bg-slate-100 text-sm font-extrabold text-slate-600">{r.client_name[0]}{r.unread > 0 && <span className="absolute -right-0.5 -top-0.5 size-2.5 rounded-full bg-brand ring-2 ring-white" />}</span>
                <span className="min-w-0 flex-1">
                  <span className="flex items-center gap-2"><b className="truncate text-sm">{r.client_name}</b><CatPill c={r.category} /></span>
                  <span className="block truncate text-xs text-muted">{r.last_text}</span>
                </span>
                <span className="flex-none text-[11px] text-slate-400"><Clock className="mr-1 inline size-3" />{ago(r.last_at)}</span>
              </Link>
            ))}
          </div>
        </Card>
      </div>
      <Card className="mt-4 flex flex-wrap items-center gap-4 p-5">
        <span className="grid size-11 place-items-center rounded-xl bg-indigo-50 text-indigo-600"><Inbox className="size-5" /></span>
        <div className="min-w-0 flex-1">
          <div className="font-extrabold">Попробуйте сами: напишите как покупатель</div>
          <div className="text-sm text-muted">Откройте демо: слева чат Авито, справа Telegram менеджера. Заявка появится здесь за секунду.</div>
        </div>
        <a href="/demo" target="_blank" className="rounded-xl bg-ink px-4 py-2.5 text-sm font-bold text-white">Открыть демо</a>
      </Card>
    </>
  );
}
