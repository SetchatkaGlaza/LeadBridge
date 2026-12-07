import { AlertTriangle, Building2, CheckCircle2, Copy, MessageCircle, PlugZap, RotateCcw, Save, Send, XCircle } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { api } from "../lib/api";
import { useSystem } from "./Layout";
import { Button, Card, Field, inputCls, PageHead, Segmented, useToast } from "./ui";

type I = {
  avito_mode: "emulator" | "real"; avito_client_id: string; avito_user_id: string; avito_client_secret: string;
  bitrix_webhook: string; bitrix_source_id: string; tg_bot_token: string; tg_chat_id: string; webhook_url: string; public_url: string; emu_webhook_subscribed: boolean;
};
type Check = { ok: boolean; message?: string; error?: string } | null;

export default function Integrations() {
  const toast = useToast();
  const { system, refresh } = useSystem();
  const [v, setV] = useState<I | null>(null);
  const [checks, setChecks] = useState<Record<string, Check>>({});
  const [busy, setBusy] = useState("");
  useEffect(() => { api<I>("/api/admin/integrations").then(setV); }, []);
  if (!v) return <div className="skeleton h-96" />;
  const set = (patch: Partial<I>) => setV({ ...v, ...patch });

  async function save(fields: (keyof I)[], label: string) {
    setBusy(`save-${label}`);
    try {
      const body = Object.fromEntries(fields.map((f) => [f, v![f]]));
      setV(await api<I>("/api/admin/integrations", { method: "PUT", json: body }));
      toast(`${label}: сохранено`);
      refresh();
    } catch (e: any) {
      toast(e.message, "err");
    } finally {
      setBusy("");
    }
  }
  async function check(kind: string, query = "") {
    setBusy(`check-${kind}`);
    try {
      const r = await api<Check>(`/api/admin/integrations/${kind}/check${query}`, { method: "POST" });
      setChecks((c) => ({ ...c, [kind]: r }));
      if (kind === "bitrix" && query) setV(await api<I>("/api/admin/integrations"));
    } finally {
      setBusy("");
    }
  }
  async function resetDemo() {
    if (!confirm("Удалить все диалоги, заявки и лиды эмулятора и загрузить демо-данные заново?")) return;
    setBusy("reset");
    try {
      await api("/api/admin/demo/reset", { method: "POST" });
      toast("Демо-данные загружены заново");
      refresh();
    } catch (e: any) {
      toast(e.message, "err");
    } finally {
      setBusy("");
    }
  }
  const copy = (t: string) => { navigator.clipboard?.writeText(t); toast("Скопировано"); };

  return (
    <>
      <PageHead title="Подключения" sub="Авито, Битрикс24 и Telegram. Пока что-то не подключено, работает встроенный эмулятор - демо не ломается" />
      <div className="grid gap-4 xl:grid-cols-3">
        {/* Авито */}
        <Card className="flex flex-col p-5">
          <Head icon={<MessageCircle className="size-5" />} tone="bg-sky-50 text-sky-600" title="Авито" sub="Messenger API: вебхук v3 + отправка сообщений" />
          <Segmented value={v.avito_mode} onChange={(m) => set({ avito_mode: m })} items={[{ value: "emulator", label: "Эмулятор" }, { value: "real", label: "Боевой режим" }]} />
          {v.avito_mode === "emulator" ? (
            <p className="mt-4 text-sm text-muted">Сообщения пишутся на странице <a href="/avito" target="_blank" className="font-bold text-brand">/avito</a> и приходят в LeadBridge тем же вебхуком, что и от настоящего Авито. Ответы уходят через эмулятор API.</p>
          ) : (
            <div className="mt-4 space-y-3">
              <Field label="client_id"><input value={v.avito_client_id} onChange={(e) => set({ avito_client_id: e.target.value })} className={inputCls} /></Field>
              <Field label="client_secret"><input value={v.avito_client_secret} onChange={(e) => set({ avito_client_secret: e.target.value })} className={inputCls} placeholder="из кабинета Авито → Для профессионалов → API" /></Field>
              <Field label="user_id (номер профиля)"><input value={v.avito_user_id} onChange={(e) => set({ avito_user_id: e.target.value })} className={inputCls} /></Field>
              <p className="text-xs text-muted">Доступ к Messenger API есть на тарифах Авито для бизнеса. Вебхуку нужен публичный HTTPS-адрес (PUBLIC_URL).</p>
            </div>
          )}
          <Field label="Адрес вебхука для Авито" className="mt-4" hint="Секрет в адресе защищает от чужих запросов">
            <div className="flex gap-2"><input readOnly value={v.webhook_url} className={`${inputCls} font-mono text-xs`} /><Button onClick={() => copy(v.webhook_url)} icon={<Copy className="size-4" />} /></div>
          </Field>
          <Result r={checks.avito} />
          <div className="mt-auto flex flex-wrap gap-2 pt-4">
            <Button variant="primary" icon={<Save className="size-4" />} busy={busy === "save-Авито"} onClick={() => save(["avito_mode", "avito_client_id", "avito_client_secret", "avito_user_id"], "Авито")}>Сохранить</Button>
            <Button busy={busy === "check-avito"} onClick={() => check("avito")}>Проверить</Button>
            <Button busy={busy === "check-avito"} onClick={() => check("avito", "?subscribe=true")}>Подписать вебхук</Button>
          </div>
        </Card>

        {/* Битрикс24 */}
        <Card className="flex flex-col p-5">
          <Head icon={<Building2 className="size-5" />} tone="bg-cyan-50 text-cyan-600" title="Битрикс24" sub="Входящий вебхук: crm.lead.add, таймлайн, статусы" />
          <Field label="Входящий вебхук" hint="Битрикс24 → Приложения → Разработчикам → Другое → Входящий вебхук, права: crm, im">
            <input value={v.bitrix_webhook} onChange={(e) => set({ bitrix_webhook: e.target.value })} placeholder="https://ваш-портал.bitrix24.ru/rest/1/код/" className={`${inputCls} font-mono text-xs`} />
          </Field>
          <div className="mt-3 text-sm">
            {v.bitrix_webhook ? <span className="font-semibold text-emerald-700">Лиды создаются на портале. Источник: {v.bitrix_source_id}</span>
              : <span className="text-muted">Вебхук не указан - лиды создаются во <a href="/bitrix" target="_blank" className="font-bold text-brand">встроенном эмуляторе</a> по тому же протоколу.</span>}
          </div>
          <div className="mt-3 flex gap-2 rounded-xl bg-amber-50 p-3 text-xs leading-relaxed text-amber-900 ring-1 ring-amber-100">
            <AlertTriangle className="size-4 flex-none text-amber-500" />
            <span>В облачном Битрикс24 (зона .ru) REST и вебхуки работают с подпиской «BitrixGPT + Маркетплейс». На бесплатном тарифе её можно включить один раз как демо на 15 дней. Когда подписки нет, ошибка видна здесь и в журнале, а заявки ждут в очереди.</span>
          </div>
          <Result r={checks.bitrix} />
          <div className="mt-auto flex flex-wrap gap-2 pt-4">
            <Button variant="primary" icon={<Save className="size-4" />} busy={busy === "save-Битрикс24"} onClick={() => save(["bitrix_webhook"], "Битрикс24")}>Сохранить</Button>
            <Button busy={busy === "check-bitrix"} onClick={() => check("bitrix")}>Проверить</Button>
            <Button busy={busy === "check-bitrix"} onClick={() => check("bitrix", "?create_source=true")}>Создать источник «Авито»</Button>
          </div>
        </Card>

        {/* Telegram */}
        <Card className="flex flex-col p-5">
          <Head icon={<Send className="size-5" />} tone="bg-indigo-50 text-indigo-600" title="Telegram" sub="Карточки заявок, кнопки, ответы через Reply" />
          <Field label="Токен бота" hint="@BotFather → /newbot → скопируйте токен"><input value={v.tg_bot_token} onChange={(e) => set({ tg_bot_token: e.target.value })} placeholder="123456789:AA…" className={`${inputCls} font-mono text-xs`} /></Field>
          <Field label="chat_id менеджеров" className="mt-3" hint="Напишите боту /start - он пришлёт ваш chat_id. Несколько - через запятую. Для группы id начинается с «-»">
            <input value={v.tg_chat_id} onChange={(e) => set({ tg_chat_id: e.target.value })} placeholder="123456789" className={inputCls} />
          </Field>
          <p className="mt-3 text-xs text-muted">Ответы менеджера бот получает опросом getUpdates: публичный адрес не нужен, работает и с ноутбука.</p>
          <Result r={checks.telegram} />
          <div className="mt-auto flex flex-wrap gap-2 pt-4">
            <Button variant="primary" icon={<Save className="size-4" />} busy={busy === "save-Telegram"} onClick={() => save(["tg_bot_token", "tg_chat_id"], "Telegram")}>Сохранить</Button>
            <Button busy={busy === "check-telegram"} onClick={() => check("telegram")}>Отправить тест</Button>
          </div>
        </Card>
      </div>
      <Card className="mt-4 flex items-start gap-3 p-5 text-sm">
        <PlugZap className="size-5 flex-none text-brand" />
        <div className="flex-1 text-muted">Секреты хранятся в базе на вашем сервере и в браузер отдаются только замаскированными (<code>1234•••xyz</code>). Значения из <code>.env</code> работают по умолчанию; то, что сохранено здесь, важнее.</div>
        {system?.demo_reset && <Button variant="soft" icon={<RotateCcw className="size-4" />} busy={busy === "reset"} onClick={resetDemo}>Вернуть демо-данные</Button>}
      </Card>
    </>
  );
}

function Head({ icon, tone, title, sub }: { icon: ReactNode; tone: string; title: string; sub: string }) {
  return (
    <div className="mb-4 flex items-center gap-3">
      <span className={`grid size-11 place-items-center rounded-xl ${tone}`}>{icon}</span>
      <div><div className="text-[17px] font-extrabold">{title}</div><div className="text-xs text-muted">{sub}</div></div>
    </div>
  );
}

function Result({ r }: { r: Check | undefined }) {
  if (!r) return null;
  return (
    <div className={`mt-3 flex gap-2 rounded-xl p-3 text-xs font-semibold ${r.ok ? "bg-emerald-50 text-emerald-800" : "bg-red-50 text-red-700"}`}>
      {r.ok ? <CheckCircle2 className="size-4 flex-none" /> : <XCircle className="size-4 flex-none" />}
      <span>{r.ok ? r.message : r.error || r.message}</span>
    </div>
  );
}
