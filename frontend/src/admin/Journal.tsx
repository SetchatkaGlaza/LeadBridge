import { RefreshCw, RotateCcw } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { api } from "../lib/api";
import { dateTime } from "../lib/format";
import { useSystem } from "./Layout";
import { Button, Card, Empty, PageHead, Segmented, useToast } from "./ui";

type Ev = { id: number; source: string; level: string; text: string; dialog_id: number | null; created_at: string };
type Job = { id: number; kind: string; status: string; attempts: number; last_error: string; dialog_id: number | null; created_at: string; next_at: string };

const SRC: Record<string, { l: string; c: string }> = {
  avito: { l: "Авито", c: "bg-sky-50 text-sky-700" }, bitrix: { l: "Битрикс24", c: "bg-cyan-50 text-cyan-700" },
  telegram: { l: "Telegram", c: "bg-indigo-50 text-indigo-700" }, system: { l: "LeadBridge", c: "bg-violet-50 text-violet-700" },
};
const KIND: Record<string, string> = { process: "Разбор сообщения", avito_send: "Отправка в Авито", crm_sync: "Синхронизация с CRM", tg_notify: "Уведомление в Telegram" };
const LVL: Record<string, string> = { error: "bg-red-500", warn: "bg-amber-500", ok: "bg-emerald-500", info: "bg-slate-300" };

export default function Journal() {
  const toast = useToast();
  const { refresh } = useSystem();
  const [tab, setTab] = useState<"events" | "queue">("events");
  const [src, setSrc] = useState("");
  const [events, setEvents] = useState<Ev[] | null>(null);
  const [jobs, setJobs] = useState<Job[] | null>(null);
  const [jobFilter, setJobFilter] = useState("");

  const load = () => {
    api<Ev[]>(`/api/admin/events?source=${src}`).then(setEvents);
    api<Job[]>(`/api/admin/outbox?status=${jobFilter}`).then(setJobs);
  };
  useEffect(() => {
    load();
    const t = setInterval(load, 4000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [src, jobFilter]);

  async function retry(id: number) {
    await api(`/api/admin/outbox/${id}/retry`, { method: "POST" });
    toast("Задача поставлена на повтор");
    load();
    refresh();
  }

  return (
    <>
      <PageHead title="Журнал" sub="Что пришло, что ушло и что пошло не так. Сбойные задачи повторяются сами: через 10 с, 30 с, 2 мин, 10 мин, 30 мин, 1 ч">
        <Segmented value={tab} onChange={setTab} items={[{ value: "events", label: "События" }, { value: "queue", label: "Очередь доставки" }]} />
        <Button variant="ghost" icon={<RefreshCw className="size-4" />} onClick={load} />
      </PageHead>
      {tab === "events" ? (
        <Card className="p-5">
          <div className="mb-4 flex flex-wrap gap-1.5">
            {[["", "Все"], ...Object.entries(SRC).map(([k, v]) => [k, v.l])].map(([k, l]) => (
              <button key={k} onClick={() => setSrc(k)} className={`rounded-full px-3 py-1.5 text-xs font-bold ${src === k ? "bg-ink text-white" : "bg-slate-100 text-muted hover:text-ink"}`}>{l}</button>
            ))}
          </div>
          <div className="divide-y divide-line">
            {events?.length === 0 && <Empty>Событий пока нет</Empty>}
            {events?.map((e) => (
              <div key={e.id} className="flex items-start gap-3 py-2.5 text-sm">
                <span className={`mt-1.5 size-2 flex-none rounded-full ${LVL[e.level] ?? LVL.info}`} />
                <span className={`w-[92px] flex-none rounded-md px-2 py-0.5 text-center text-[11px] font-bold ${SRC[e.source]?.c ?? "bg-slate-100"}`}>{SRC[e.source]?.l ?? e.source}</span>
                <span className={`min-w-0 flex-1 ${e.level === "error" ? "font-semibold text-red-700" : ""}`}>{e.text}</span>
                {e.dialog_id && <Link to={`/admin/dialogs/${e.dialog_id}`} className="flex-none text-xs font-bold text-brand">диалог #{e.dialog_id}</Link>}
                <span className="w-[92px] flex-none text-right text-xs text-slate-400">{dateTime(e.created_at)}</span>
              </div>
            ))}
          </div>
        </Card>
      ) : (
        <Card className="overflow-hidden">
          <div className="flex gap-1.5 p-4">
            {[["", "Все"], ["pending", "Ждут"], ["failed", "Ошибки"], ["done", "Выполнены"]].map(([k, l]) => (
              <button key={k} onClick={() => setJobFilter(k)} className={`rounded-full px-3 py-1.5 text-xs font-bold ${jobFilter === k ? "bg-ink text-white" : "bg-slate-100 text-muted hover:text-ink"}`}>{l}</button>
            ))}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] text-sm">
              <thead className="bg-slate-50 text-left text-xs font-bold uppercase tracking-wider text-muted">
                <tr><th className="px-4 py-3">#</th><th className="px-4 py-3">Задача</th><th className="px-4 py-3">Статус</th><th className="px-4 py-3">Попыток</th><th className="px-4 py-3">Ошибка</th><th className="px-4 py-3">Создана</th><th /></tr>
              </thead>
              <tbody className="divide-y divide-line">
                {jobs?.map((j) => (
                  <tr key={j.id}>
                    <td className="px-4 py-2.5 text-muted tnum">{j.id}</td>
                    <td className="px-4 py-2.5 font-semibold">{KIND[j.kind] ?? j.kind}{j.dialog_id && <Link to={`/admin/dialogs/${j.dialog_id}`} className="ml-2 text-xs font-bold text-brand">#{j.dialog_id}</Link>}</td>
                    <td className="px-4 py-2.5"><span className={`rounded-full px-2.5 py-1 text-xs font-bold ${j.status === "done" ? "bg-emerald-50 text-emerald-700" : j.status === "failed" ? "bg-red-50 text-red-700" : "bg-amber-50 text-amber-700"}`}>{{ done: "выполнена", failed: "ошибка", pending: "ждёт" }[j.status] ?? j.status}</span></td>
                    <td className="px-4 py-2.5 tnum">{j.attempts}</td>
                    <td className="max-w-[360px] truncate px-4 py-2.5 text-xs text-red-600" title={j.last_error}>{j.last_error}</td>
                    <td className="whitespace-nowrap px-4 py-2.5 text-muted">{dateTime(j.created_at)}</td>
                    <td className="px-4 py-2.5">{j.status !== "done" && <Button variant="soft" className="!px-2.5 !py-1.5" icon={<RotateCcw className="size-3.5" />} onClick={() => retry(j.id)}>Повторить</Button>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {jobs?.length === 0 && <div className="p-6"><Empty>Задач нет</Empty></div>}
          </div>
        </Card>
      )}
    </>
  );
}
