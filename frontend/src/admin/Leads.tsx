import { AlertTriangle, Download, ExternalLink, MessagesSquare } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { api, withToken } from "../lib/api";
import { dateTime } from "../lib/format";
import { price } from "../lib/tghtml";
import { Card, CatPill, Empty, PageHead, Segmented, STATUS, StatusPill } from "./ui";

type Lead = { id: number; dialog_id: number; title: string; name: string; phone: string; email: string; budget: number; category: string; status: string; crm_id: string; crm_url: string; crm_error: string; item_title: string; item_price: number; created_at: string };

export default function Leads() {
  const [status, setStatus] = useState("");
  const [rows, setRows] = useState<Lead[] | null>(null);
  useEffect(() => {
    const load = () => api<Lead[]>(`/api/admin/leads?status=${status}`).then(setRows);
    load();
    const t = setInterval(load, 4000);
    return () => clearInterval(t);
  }, [status]);
  const list = (rows ?? []).filter((r) => status || r.status !== "spam");

  return (
    <>
      <PageHead title="Заявки" sub="Каждый чат с Авито становится заявкой. Статус синхронизируется с лидом в Битрикс24">
        <Segmented value={status} onChange={setStatus} items={[{ value: "", label: "Все" }, ...["new", "work", "won", "lost", "spam"].map((s) => ({ value: s, label: STATUS[s].label }))]} />
        <a href={withToken("/api/admin/leads.csv")} className="inline-flex items-center gap-2 rounded-xl border border-line bg-white px-3.5 py-2.5 text-sm font-bold hover:border-slate-300"><Download className="size-4" /> CSV</a>
      </PageHead>
      <Card className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[920px] text-sm">
            <thead className="bg-slate-50 text-left text-xs font-bold uppercase tracking-wider text-muted">
              <tr><th className="px-4 py-3">№</th><th className="px-4 py-3">Клиент</th><th className="px-4 py-3">Объявление</th><th className="px-4 py-3">Тип</th><th className="px-4 py-3">Статус</th><th className="px-4 py-3">Битрикс24</th><th className="px-4 py-3">Создана</th><th /></tr>
            </thead>
            <tbody className="divide-y divide-line">
              {list.map((r) => (
                <tr key={r.id} className="hover:bg-slate-50/60">
                  <td className="px-4 py-3 font-bold text-muted tnum">{r.id}</td>
                  <td className="px-4 py-3"><div className="font-bold">{r.name || "Покупатель"}</div><div className="text-xs text-muted">{r.phone || "телефон не указан"}</div></td>
                  <td className="max-w-[260px] px-4 py-3"><div className="truncate">{r.item_title}</div><div className="text-xs text-muted">{r.item_price ? price(r.item_price) : ""}{r.budget ? ` · бюджет ${price(r.budget)}` : ""}</div></td>
                  <td className="px-4 py-3"><CatPill c={r.category} /></td>
                  <td className="px-4 py-3"><StatusPill s={r.status} /></td>
                  <td className="px-4 py-3">
                    {r.crm_id ? <a href={r.crm_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-bold text-brand">#{r.crm_id} <ExternalLink className="size-3.5" /></a>
                      : r.crm_error ? <span className="inline-flex items-center gap-1 text-xs font-bold text-red-600" title={r.crm_error}><AlertTriangle className="size-3.5" /> ошибка</span>
                      : <span className="text-xs text-slate-400">{r.status === "spam" ? "не передаётся" : "в очереди"}</span>}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3 text-muted">{dateTime(r.created_at)}</td>
                  <td className="px-4 py-3"><Link to={`/admin/dialogs/${r.dialog_id}`} className="grid size-8 place-items-center rounded-lg bg-slate-100 text-muted hover:text-ink" title="Открыть диалог"><MessagesSquare className="size-4" /></Link></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {rows && list.length === 0 && <div className="p-6"><Empty>Заявок с таким статусом нет</Empty></div>}
      </Card>
    </>
  );
}
