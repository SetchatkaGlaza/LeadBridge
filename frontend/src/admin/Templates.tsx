import { Bot, Clock, RotateCcw, Save, Wand2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { Button, CATS, Card, Field, inputCls, PageHead, Toggle, useToast } from "./ui";

type Tpl = { enabled: boolean; auto: string; draft: string };
type S = { templates: Record<string, Tpl>; work_hours: any; behavior: any; placeholders: Record<string, string> };

const SAMPLES: Record<string, string> = {
  order: "Здравствуйте! Хочу купить, нужна доставка. Меня зовут Анна, +7 921 123-45-67",
  price: "Какая последняя цена? Бюджет до 30 тыс. Это Дмитрий",
  question: "Подскажите, из какого материала и какие размеры?",
  complaint: "Пришёл с трещиной! Верните деньги. Игорь",
};
const DAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];

export default function Templates() {
  const toast = useToast();
  const [s, setS] = useState<S | null>(null);
  const [cat, setCat] = useState("order");
  const [sample, setSample] = useState(SAMPLES.order);
  const [preview, setPreview] = useState<any>(null);
  const [saving, setSaving] = useState(false);
  const focused = useRef<{ el: HTMLTextAreaElement; field: "auto" | "draft" } | null>(null);

  useEffect(() => { api<S>("/api/admin/settings").then(setS); }, []);
  useEffect(() => { setSample(SAMPLES[cat] ?? ""); }, [cat]);
  useEffect(() => {
    if (!s || !sample.trim()) return;
    const t = setTimeout(() => {
      api("/api/admin/rules/test", { method: "POST", json: { text: sample, templates: s.templates, category: cat } }).then(setPreview).catch(() => {});
    }, 350);
    return () => clearTimeout(t);
  }, [s, sample, cat]);

  if (!s) return <div className="skeleton h-96" />;
  const tpl = s.templates[cat];
  const setTpl = (patch: Partial<Tpl>) => setS({ ...s, templates: { ...s.templates, [cat]: { ...tpl, ...patch } } });

  function insert(ph: string) {
    const f = focused.current;
    const field = f?.field ?? "auto";
    const el = f?.el;
    const cur = tpl[field];
    const pos = el ? el.selectionStart : cur.length;
    const next = cur.slice(0, pos) + `{${ph}}` + cur.slice(el ? el.selectionEnd : cur.length);
    setTpl({ [field]: next } as Partial<Tpl>);
    setTimeout(() => { el?.focus(); el?.setSelectionRange(pos + ph.length + 2, pos + ph.length + 2); }, 0);
  }

  async function save() {
    setSaving(true);
    try {
      await api("/api/admin/settings/templates", { method: "PUT", json: s!.templates });
      await api("/api/admin/settings/work_hours", { method: "PUT", json: s!.work_hours });
      await api("/api/admin/settings/behavior", { method: "PUT", json: s!.behavior });
      toast("Шаблоны и настройки сохранены");
    } catch (e: any) {
      toast(e.message, "err");
    } finally {
      setSaving(false);
    }
  }

  const area = (field: "auto" | "draft", rows: number) => (
    <textarea value={tpl[field]} rows={rows} onFocus={(e) => (focused.current = { el: e.currentTarget, field })} onChange={(e) => setTpl({ [field]: e.target.value } as Partial<Tpl>)} className={`${inputCls} font-mono text-[13px] leading-relaxed`} />
  );

  return (
    <>
      <PageHead title="Шаблоны ответов" sub="Ответы «как от ИИ» без нейросети: подставляются имя, товар, цена, приветствие по времени суток и недостающие вопросы">
        <Button variant="primary" icon={<Save className="size-4" />} busy={saving} onClick={save}>Сохранить</Button>
      </PageHead>
      <div className="mb-4 flex flex-wrap gap-2">
        {["order", "price", "question", "complaint"].map((c) => (
          <button key={c} onClick={() => setCat(c)} className={`flex items-center gap-2 rounded-xl px-4 py-2.5 text-sm font-bold transition ${cat === c ? "bg-ink text-white" : "bg-white text-muted ring-1 ring-line hover:text-ink"}`}>
            <span className="size-2 rounded-full" style={{ background: CATS[c].color }} />{CATS[c].label}
          </button>
        ))}
      </div>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_420px]">
        <div className="space-y-4">
          <Card className="space-y-4 p-5">
            <Toggle checked={tpl.enabled} onChange={(v) => setTpl({ enabled: v })} label="Автоответ включён" hint="Покупатель получает его сразу после первого сообщения (жалоба - и посреди диалога)" />
            <Field label="Автоответ покупателю" hint="Несколько вариантов разделяйте строкой «---»: разные покупатели получат разные формулировки">{area("auto", 7)}</Field>
            <Field label="Черновик для менеджера" hint="Подробный ответ: менеджер отправляет его одной кнопкой в Telegram или вставляет в админке">{area("draft", 4)}</Field>
            <div>
              <div className="mb-1.5 text-[12.5px] font-bold text-muted">Подстановки - нажмите, чтобы вставить в поле под курсором</div>
              <div className="flex flex-wrap gap-1.5">
                {Object.entries(s.placeholders).map(([k, v]) => (
                  <button key={k} onClick={() => insert(k)} title={v} className="rounded-lg bg-brand-soft px-2 py-1 font-mono text-xs font-bold text-brand hover:bg-indigo-100">{`{${k}}`}</button>
                ))}
              </div>
            </div>
          </Card>
          <Card className="grid gap-5 p-5 md:grid-cols-2">
            <div className="space-y-3">
              <div className="flex items-center gap-2 font-extrabold"><Clock className="size-4 text-amber-500" /> Рабочее время</div>
              <Toggle checked={s.work_hours.enabled} onChange={(v) => setS({ ...s, work_hours: { ...s.work_hours, enabled: v } })} label="Учитывать в ответах" hint="Ночью и в выходные бот предупредит, когда ответит менеджер" />
              <div className="flex items-center gap-2">
                <input type="time" value={s.work_hours.from} onChange={(e) => setS({ ...s, work_hours: { ...s.work_hours, from: e.target.value } })} className={inputCls} />
                <span className="text-muted">-</span>
                <input type="time" value={s.work_hours.to} onChange={(e) => setS({ ...s, work_hours: { ...s.work_hours, to: e.target.value } })} className={inputCls} />
              </div>
              <div className="flex gap-1">
                {DAYS.map((d, i) => {
                  const on = s.work_hours.days.includes(i + 1);
                  return <button key={d} onClick={() => setS({ ...s, work_hours: { ...s.work_hours, days: on ? s.work_hours.days.filter((x: number) => x !== i + 1) : [...s.work_hours.days, i + 1].sort() } })} className={`h-9 flex-1 rounded-lg text-xs font-bold ${on ? "bg-ink text-white" : "bg-slate-100 text-slate-400"}`}>{d}</button>;
                })}
              </div>
            </div>
            <div className="space-y-3">
              <div className="flex items-center gap-2 font-extrabold"><Bot className="size-4 text-violet-500" /> Поведение</div>
              <Toggle checked={s.behavior.auto_reply} onChange={(v) => setS({ ...s, behavior: { ...s.behavior, auto_reply: v } })} label="Автоответы включены" />
              <Toggle checked={s.behavior.crm_skip_spam} onChange={(v) => setS({ ...s, behavior: { ...s.behavior, crm_skip_spam: v } })} label="Не передавать спам в CRM" />
              <Toggle checked={s.behavior.notify_spam} onChange={(v) => setS({ ...s, behavior: { ...s.behavior, notify_spam: v } })} label="Уведомлять о спаме в Telegram" />
              <Toggle checked={s.behavior.bitrix_notify} onChange={(v) => setS({ ...s, behavior: { ...s.behavior, bitrix_notify: v } })} label="Уведомление в Битрикс24" hint="Колокольчик ответственному (im.notify)" />
              <Field label="Задержка автоответа, сек" hint="0 - мгновенно; 20-40 с выглядит «по-человечески»">
                <input type="number" min={0} max={300} value={s.behavior.auto_reply_delay} onChange={(e) => setS({ ...s, behavior: { ...s.behavior, auto_reply_delay: Number(e.target.value) } })} className={inputCls} />
              </Field>
            </div>
          </Card>
        </div>

        <Card className="h-fit p-5 xl:sticky xl:top-6">
          <div className="mb-3 flex items-center justify-between">
            <div className="flex items-center gap-2 font-extrabold"><Wand2 className="size-4 text-violet-500" /> Предпросмотр</div>
            <button onClick={() => setSample(SAMPLES[cat])} className="text-muted hover:text-ink" title="Пример по умолчанию"><RotateCcw className="size-4" /></button>
          </div>
          <Field label="Сообщение покупателя"><textarea value={sample} onChange={(e) => setSample(e.target.value)} rows={3} className={inputCls} /></Field>
          {preview && (
            <div className="mt-4 space-y-3 text-sm">
              <div className="flex flex-wrap gap-1.5 text-xs">
                {preview.extracted.name && <span className="rounded-full bg-slate-100 px-2 py-1 font-bold">Имя: {preview.extracted.name}</span>}
                {preview.extracted.phone && <span className="rounded-full bg-slate-100 px-2 py-1 font-bold">{preview.extracted.phone}</span>}
                {preview.extracted.budget > 0 && <span className="rounded-full bg-slate-100 px-2 py-1 font-bold">Бюджет {preview.extracted.budget}</span>}
                <span className="rounded-full bg-slate-100 px-2 py-1 font-bold">Сейчас {preview.local_time}</span>
              </div>
              <div>
                <div className="mb-1 text-[11px] font-extrabold uppercase tracking-wider text-violet-600">Автоответ</div>
                <div className="whitespace-pre-wrap rounded-2xl rounded-tl-md bg-violet-50 p-3 ring-1 ring-violet-100">{preview.auto || <span className="text-muted">выключен</span>}</div>
              </div>
              <div>
                <div className="mb-1 text-[11px] font-extrabold uppercase tracking-wider text-emerald-600">Черновик менеджеру</div>
                <div className="whitespace-pre-wrap rounded-2xl rounded-tl-md bg-emerald-50 p-3 ring-1 ring-emerald-100">{preview.draft || <span className="text-muted">нет</span>}</div>
              </div>
            </div>
          )}
        </Card>
      </div>
    </>
  );
}
