import { ArrowRight, Bot, Building2, FileJson, LayoutDashboard, MessageCircle, RefreshCcw, ShieldCheck, Sparkles, Timer } from "lucide-react";
import { Link } from "react-router";
import { Logo } from "../components/Logo";

const FEATURES = [
  { icon: Timer, title: "Автоответ за 5 секунд", text: "Покупатель сразу получает вежливый ответ по шаблону: с именем, товаром, ценой и учётом рабочего времени." },
  { icon: Sparkles, title: "Разбор как у ИИ, но без ИИ", text: "Правила определяют тип обращения (заказ, торг, вопрос, жалоба, спам), находят имя, телефон и бюджет." },
  { icon: Building2, title: "Лид в Битрикс24", text: "Лид с телефоном, источником и перепиской создаётся через вебхук. Новые сообщения попадают в таймлайн." },
  { icon: Bot, title: "Ответ из Telegram", text: "Менеджер видит карточку заявки с черновиком ответа, отвечает через Reply или одной кнопкой." },
  { icon: RefreshCcw, title: "Ничего не теряется", text: "Очередь с повторами: если Битрикс24 или Telegram недоступны, заявка дойдёт, когда сервис оживёт." },
  { icon: ShieldCheck, title: "Свой сервер", text: "Docker, SQLite или PostgreSQL. Секреты не уходят в браузер, вебхук защищён секретным адресом." },
];

export default function Home() {
  return (
    <div className="min-h-screen bg-[#0b1020] text-white">
      <div className="mx-auto max-w-[1180px] px-5 py-6">
        <header className="flex items-center justify-between">
          <Logo dark />
          <nav className="flex items-center gap-1 text-sm font-semibold text-slate-300">
            <Link to="/demo" className="rounded-xl px-3 py-2 hover:bg-white/5 hover:text-white">Демо</Link>
            <Link to="/admin" className="rounded-xl px-3 py-2 hover:bg-white/5 hover:text-white">Админка</Link>
            <a href="/docs" className="hidden rounded-xl px-3 py-2 hover:bg-white/5 hover:text-white sm:block">API</a>
          </nav>
        </header>

        <section className="grid items-center gap-10 py-14 lg:grid-cols-[1.1fr_1fr] lg:py-20">
          <div>
            <span className="inline-flex items-center gap-2 rounded-full bg-white/5 px-3 py-1.5 text-xs font-bold text-cyan-300 ring-1 ring-white/10">
              <MessageCircle className="size-3.5" /> Авито → Битрикс24 + Telegram
            </span>
            <h1 className="mt-5 text-[40px] font-extrabold leading-[1.05] tracking-tight sm:text-[56px]">
              Ни одна заявка с Авито <span className="brand-text">не потеряется</span>
            </h1>
            <p className="mt-5 max-w-[560px] text-[17px] leading-relaxed text-slate-300">
              LeadBridge принимает сообщения покупателей, сразу отвечает им, создаёт лид в CRM и присылает менеджеру
              карточку в Telegram - с телефоном, сводкой и готовым ответом.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link to="/demo" className="brand-grad inline-flex items-center gap-2 rounded-2xl px-5 py-3.5 text-[15px] font-extrabold text-white shadow-[0_14px_40px_-14px_rgba(59,130,246,.8)]">
                Открыть живое демо <ArrowRight className="size-4" />
              </Link>
              <Link to="/admin" className="inline-flex items-center gap-2 rounded-2xl bg-white/5 px-5 py-3.5 text-[15px] font-bold ring-1 ring-white/15 hover:bg-white/10">
                <LayoutDashboard className="size-4" /> Админка
              </Link>
            </div>
            <p className="mt-3 text-xs text-slate-500">Вход в админку демо: admin / admin123</p>
          </div>

          <Flow />
        </section>

        <section className="grid gap-4 pb-14 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((f) => (
            <div key={f.title} className="rounded-3xl bg-white/[.04] p-6 ring-1 ring-white/10">
              <f.icon className="size-6 text-cyan-300" />
              <h3 className="mt-4 text-[17px] font-extrabold">{f.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-slate-400">{f.text}</p>
            </div>
          ))}
        </section>

        <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-white/10 py-6 text-xs text-slate-500">
          <span>LeadBridge · SetchatkaGlaza Studio</span>
          <span className="flex gap-4">
            <Link to="/avito" className="hover:text-white">Эмулятор Авито</Link>
            <Link to="/bitrix" className="hover:text-white">Эмулятор Битрикс24</Link>
            <a href="/docs" className="inline-flex items-center gap-1 hover:text-white"><FileJson className="size-3.5" /> OpenAPI</a>
          </span>
        </footer>
      </div>
    </div>
  );
}

function Flow() {
  const node = "rounded-2xl bg-white/[.06] px-4 py-3 ring-1 ring-white/10";
  return (
    <div className="relative rounded-[28px] bg-gradient-to-br from-white/[.07] to-white/[.02] p-6 ring-1 ring-white/10">
      <div className={`${node} max-w-[300px]`}>
        <div className="text-[11px] font-bold uppercase tracking-wider text-sky-300">Авито · новое сообщение</div>
        <div className="mt-1 text-sm">«Шкаф ещё актуален? Хочу купить, нужна доставка. Я Анна, +7 921 123-45-67»</div>
      </div>
      <div className="my-3 ml-8 h-6 w-px bg-gradient-to-b from-sky-400 to-violet-400" />
      <div className="brand-grad rounded-2xl p-[1.5px]">
        <div className="rounded-2xl bg-[#111833] px-4 py-3">
          <div className="text-[11px] font-bold uppercase tracking-wider text-violet-300">LeadBridge · 0,3 с</div>
          <div className="mt-2 flex flex-wrap gap-1.5 text-xs font-bold">
            <span className="rounded-full bg-emerald-400/15 px-2 py-1 text-emerald-300">Заказ 88%</span>
            <span className="rounded-full bg-white/10 px-2 py-1">Анна</span>
            <span className="rounded-full bg-white/10 px-2 py-1">+7 (921) 123-45-67</span>
            <span className="rounded-full bg-white/10 px-2 py-1">доставка</span>
          </div>
        </div>
      </div>
      <div className="my-3 ml-8 h-6 w-px bg-gradient-to-b from-violet-400 to-cyan-400" />
      <div className="grid gap-3 sm:grid-cols-3">
        <div className={node}><div className="text-[11px] font-bold text-sky-300">Покупателю</div><div className="mt-1 text-xs text-slate-300">«Добрый день, Анна! Заявку передала менеджеру…»</div></div>
        <div className={node}><div className="text-[11px] font-bold text-cyan-300">Битрикс24</div><div className="mt-1 text-xs text-slate-300">Лид #128 с телефоном и перепиской</div></div>
        <div className={node}><div className="text-[11px] font-bold text-violet-300">Telegram</div><div className="mt-1 text-xs text-slate-300">Карточка + черновик ответа</div></div>
      </div>
    </div>
  );
}
