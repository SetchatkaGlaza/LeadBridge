import { FlaskConical, Plus, Save, X } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { Button, CATS, Card, CatPill, inputCls, PageHead, useToast } from "./ui";

type KW = Record<string, Record<string, number>>;
const ORDER = ["order", "price", "question", "complaint", "spam"];
const EXAMPLES = [
  "Здравствуйте! Шкаф ещё актуален? Хочу купить, доставка в Череповец. Я Анна, 8 921 123-45-67",
  "Отдадите за 28к? Последняя цена какая?",
  "Купил комод, ящик сломался через неделю. Это брак, верните деньги",
  "Продвижение объявлений, подписчики! Пишите в whatsapp",
];

export default function Rules() {
  const toast = useToast();
  const [kw, setKw] = useState<KW | null>(null);
  const [cat, setCat] = useState("order");
  const [word, setWord] = useState("");
  const [weight, setWeight] = useState(3);
  const [text, setText] = useState(EXAMPLES[0]);
  const [res, setRes] = useState<any>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => { api("/api/admin/settings").then((s) => setKw(s.keywords)); }, []);
  useEffect(() => {
    if (!text.trim()) return;
    const t = setTimeout(() => api("/api/admin/rules/test", { method: "POST", json: { text } }).then(setRes).catch(() => {}), 300);
    return () => clearTimeout(t);
  }, [text, kw]);

  if (!kw) return <div className="skeleton h-96" />;
  const words = Object.entries(kw[cat] ?? {}).sort((a, b) => b[1] - a[1]);
  const maxScore = res ? Math.max(1, ...Object.values(res.scores as Record<string, number>)) : 1;

  function add() {
    const w = word.trim().toLowerCase();
    if (!w) return;
    setKw({ ...kw!, [cat]: { ...kw![cat], [w]: weight } });
    setWord("");
  }
  function remove(w: string) {
    const next = { ...kw![cat] };
    delete next[w];
    setKw({ ...kw!, [cat]: next });
  }
  async function save() {
    setSaving(true);
    try {
      await api("/api/admin/settings/keywords", { method: "PUT", json: kw });
      toast("Правила сохранены - применяются к новым сообщениям");
      setText((t) => t + " ");
    } catch (e: any) {
      toast(e.message, "err");
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <PageHead title="Правила разбора" sub="Тип обращения определяется по ключевым словам с весами (ищется начало слова: «купл» найдёт «куплю» и «купли»). Телефон, имя и бюджет - регулярными выражениями">
        <Button variant="primary" icon={<Save className="size-4" />} busy={saving} onClick={save}>Сохранить правила</Button>
      </PageHead>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_440px]">
        <Card className="p-5">
          <div className="mb-4 flex flex-wrap gap-2">
            {ORDER.map((c) => (
              <button key={c} onClick={() => setCat(c)} className={`flex items-center gap-2 rounded-xl px-3.5 py-2 text-sm font-bold transition ${cat === c ? "bg-ink text-white" : "bg-slate-50 text-muted hover:text-ink"}`}>
                <span className="size-2 rounded-full" style={{ background: CATS[c].color }} />{CATS[c].label}<span className="opacity-50">{Object.keys(kw[c] ?? {}).length}</span>
              </button>
            ))}
          </div>
          <form onSubmit={(e) => { e.preventDefault(); add(); }} className="mb-4 flex gap-2">
            <input value={word} onChange={(e) => setWord(e.target.value)} placeholder="Слово или фраза, например «забронир»" className={inputCls} />
            <select value={weight} onChange={(e) => setWeight(Number(e.target.value))} className={`${inputCls} w-28`}>
              {[1, 2, 3, 4, 5, 6, 8, 10].map((w) => <option key={w} value={w}>вес {w}</option>)}
            </select>
            <Button type="submit" icon={<Plus className="size-4" />}>Добавить</Button>
          </form>
          <div className="flex flex-wrap gap-1.5">
            {words.map(([w, v]) => {
              const hit = res?.hits?.[cat]?.includes(w);
              return (
                <span key={w} className={`group inline-flex items-center gap-1.5 rounded-lg py-1 pl-2.5 pr-1 text-[13px] font-semibold ring-1 transition ${hit ? "bg-amber-100 ring-amber-300" : "bg-slate-50 ring-line"}`}>
                  {w}<span className="rounded bg-white px-1 text-[11px] font-extrabold text-muted">{v}</span>
                  <button onClick={() => remove(w)} className="rounded p-0.5 text-slate-300 hover:bg-white hover:text-red-500"><X className="size-3.5" /></button>
                </span>
              );
            })}
          </div>
          <p className="mt-4 text-xs text-muted">Подсвечены слова, найденные в тестовом сообщении. Жалоба получает приоритет: недовольному клиенту нужен человек, а не прайс. Ссылки и t.me добавляют баллы спаму.</p>
        </Card>

        <Card className="h-fit p-5 xl:sticky xl:top-6">
          <div className="mb-3 flex items-center gap-2 font-extrabold"><FlaskConical className="size-4 text-brand" /> Песочница</div>
          <textarea value={text} onChange={(e) => setText(e.target.value)} rows={4} className={inputCls} />
          <div className="mt-2 flex flex-wrap gap-1.5">
            {EXAMPLES.map((e, i) => <button key={i} onClick={() => setText(e)} className="rounded-lg bg-slate-100 px-2 py-1 text-[11px] font-bold text-muted hover:text-ink">Пример {i + 1}</button>)}
          </div>
          {res && (
            <div className="mt-4 space-y-4">
              <div className="flex items-center justify-between"><CatPill c={res.category} conf={res.confidence} /><span className="text-xs text-muted">уверенность</span></div>
              <div className="space-y-1.5">
                {ORDER.map((c) => (
                  <div key={c} className="flex items-center gap-2 text-xs">
                    <span className="w-24 font-semibold text-muted">{CATS[c].label}</span>
                    <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full transition-all" style={{ width: `${(res.scores[c] / maxScore) * 100}%`, background: CATS[c].color }} /></div>
                    <b className="w-6 text-right tnum">{res.scores[c]}</b>
                  </div>
                ))}
              </div>
              <div className="grid grid-cols-2 gap-2 text-sm">
                {[["Имя", res.extracted.name], ["Телефон", res.extracted.phone], ["Бюджет", res.extracted.budget ? `${res.extracted.budget} ₽` : ""], ["Доставка", res.extracted.delivery ? "нужна" : ""]].map(([k, v]) => (
                  <div key={k} className="rounded-xl bg-slate-50 p-2.5"><div className="text-[11px] font-bold text-muted">{k}</div><div className="truncate font-bold">{v || <span className="font-normal text-slate-400">-</span>}</div></div>
                ))}
              </div>
              <div className="rounded-xl bg-violet-50 p-3 text-sm ring-1 ring-violet-100"><div className="mb-1 text-[11px] font-extrabold uppercase tracking-wider text-violet-600">Сводка для менеджера</div>{res.summary}</div>
            </div>
          )}
        </Card>
      </div>
    </>
  );
}
