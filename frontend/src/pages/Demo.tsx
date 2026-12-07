import { ArrowRight, Building2, LayoutDashboard } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import AvitoChat from "../components/AvitoChat";
import { Logo } from "../components/Logo";
import TelegramPhone from "../components/TelegramPhone";
import { api } from "../lib/api";

/** Живое демо: слева покупатель пишет в «Авито», справа менеджер получает заявку в «Telegram». */
export default function Demo() {
  const [ok, setOk] = useState<boolean | null>(null);
  useEffect(() => { api("/api/emulator/scenarios").then(() => setOk(true)).catch(() => setOk(false)); }, []);

  return (
    <div className="flex min-h-screen flex-col bg-[#eef1f6]">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line bg-white px-5 py-3">
        <Link to="/"><Logo /></Link>
        <div className="hidden items-center gap-2 text-[13px] font-semibold text-muted lg:flex">
          <Step n={1} t="Покупатель пишет в Авито" /><ArrowRight className="size-3.5" />
          <Step n={2} t="LeadBridge разбирает и отвечает" /><ArrowRight className="size-3.5" />
          <Step n={3} t="Лид в CRM, карточка в Telegram" />
        </div>
        <div className="flex gap-2">
          <Link to="/bitrix" target="_blank" className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-white px-3 py-2 text-sm font-bold hover:border-slate-300"><Building2 className="size-4" /> CRM</Link>
          <Link to="/admin" className="inline-flex items-center gap-1.5 rounded-xl bg-ink px-3 py-2 text-sm font-bold text-white"><LayoutDashboard className="size-4" /> Админка</Link>
        </div>
      </header>
      {ok === false ? (
        <div className="grid flex-1 place-items-center p-10 text-center text-muted">Демо доступно только в режиме эмулятора Авито (AVITO_MODE=emulator).</div>
      ) : (
        <main className="mx-auto grid w-full max-w-[1500px] flex-1 gap-5 p-4 lg:grid-cols-[1fr_440px] lg:p-6">
          <section className="flex min-h-[640px] flex-col">
            <Label color="bg-[#00aaff]" text="Авито · вы покупатель" />
            <div className="min-h-0 flex-1 overflow-hidden rounded-3xl border border-line shadow-[var(--shadow-card)] lg:h-[calc(100vh-150px)]">
              <AvitoChat compact={false} />
            </div>
          </section>
          <section className="flex flex-col">
            <Label color="bg-[#517da2]" text="Telegram · так видит менеджер" />
            <TelegramPhone source="demo" height="h-[640px] lg:h-[calc(100vh-150px)]" />
          </section>
        </main>
      )}
    </div>
  );
}

function Step({ n, t }: { n: number; t: string }) {
  return <span className="flex items-center gap-1.5"><span className="brand-grad grid size-5 place-items-center rounded-full text-[11px] font-extrabold text-white">{n}</span>{t}</span>;
}

function Label({ color, text }: { color: string; text: string }) {
  return <div className="mb-2 flex items-center gap-2 px-1 text-xs font-extrabold uppercase tracking-wider text-slate-500"><span className={`size-2 rounded-full ${color}`} />{text}</div>;
}
