import { Activity, Building2, ExternalLink, FlaskConical, Inbox, LayoutDashboard, LogOut, Menu, MessagesSquare, PlugZap, Send, Wand2 } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router";
import { Logo } from "../components/Logo";
import { api, auth } from "../lib/api";

export type System = {
  avito: "emulator" | "real"; bitrix: "emulator" | "real"; telegram: "real" | "feed";
  badges: { unread: number; new_leads: number; failed: number; pending: number }; company: string; demo_reset: boolean;
};
const SysCtx = createContext<{ system: System | null; refresh: () => void }>({ system: null, refresh: () => {} });
export const useSystem = () => useContext(SysCtx);

const NAV = [
  { to: "/admin", icon: LayoutDashboard, label: "Сводка", end: true },
  { to: "/admin/dialogs", icon: MessagesSquare, label: "Диалоги", badge: "unread" },
  { to: "/admin/leads", icon: Inbox, label: "Заявки", badge: "new_leads" },
  { to: "/admin/telegram", icon: Send, label: "Telegram" },
  { to: "/admin/templates", icon: Wand2, label: "Шаблоны ответов" },
  { to: "/admin/rules", icon: FlaskConical, label: "Правила разбора" },
  { to: "/admin/integrations", icon: PlugZap, label: "Подключения" },
  { to: "/admin/journal", icon: Activity, label: "Журнал", badge: "failed" },
] as const;

export default function Layout() {
  const nav = useNavigate();
  const loc = useLocation();
  const [open, setOpen] = useState(false);
  const [system, setSystem] = useState<System | null>(null);
  const refresh = useCallback(() => { api<System>("/api/admin/system").then(setSystem).catch(() => {}); }, []);
  useEffect(() => setOpen(false), [loc.pathname]);
  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 5000);
    return () => clearInterval(t);
  }, [refresh, loc.pathname]);
  const logout = () => { auth.clear(); nav("/admin/login"); };
  const mode = (ok: boolean, a: string, b: string) => <span className={`flex items-center gap-2 ${ok ? "text-emerald-300" : "text-amber-200"}`}><span className={`size-1.5 rounded-full ${ok ? "bg-emerald-400" : "bg-amber-400"}`} />{ok ? a : b}</span>;

  return (
    <SysCtx.Provider value={{ system, refresh }}>
      <div className="min-h-screen bg-canvas lg:pl-[256px]">
        <aside className={`fixed inset-y-0 left-0 z-40 flex w-[256px] flex-col bg-[#0b1020] p-4 text-slate-300 transition-transform lg:translate-x-0 ${open ? "translate-x-0" : "-translate-x-full"}`}>
          <div className="px-2 py-2"><Logo dark /></div>
          <div className="mt-4 truncate rounded-xl bg-white/5 px-3 py-2.5 text-sm font-bold text-white ring-1 ring-white/10">{system?.company ?? "…"}</div>
          <nav className="mt-4 flex-1 space-y-1 overflow-y-auto">
            {NAV.map((n) => {
              const count = "badge" in n && system ? system.badges[n.badge] : 0;
              return (
                <NavLink key={n.to} to={n.to} end={"end" in n ? n.end : false} className={({ isActive }) => `flex items-center gap-3 rounded-xl px-3 py-2.5 text-[14.5px] font-semibold transition ${isActive ? "bg-white/10 text-white" : "hover:bg-white/5 hover:text-white"}`}>
                  <n.icon className="size-[18px]" strokeWidth={1.9} />
                  <span className="flex-1">{n.label}</span>
                  {count > 0 && <span className={`rounded-full px-2 py-0.5 text-[11px] font-extrabold ${"badge" in n && n.badge === "failed" ? "bg-red-500/20 text-red-300" : "brand-grad text-white"}`}>{count}</span>}
                </NavLink>
              );
            })}
          </nav>
          {system && (
            <div className="mb-3 space-y-1.5 rounded-xl bg-white/5 p-3 text-xs font-semibold ring-1 ring-white/10">
              {mode(system.avito === "real", "Авито: боевой режим", "Авито: эмулятор")}
              {mode(system.bitrix === "real", "Битрикс24: портал", "Битрикс24: эмулятор")}
              {mode(system.telegram === "real", "Telegram: бот подключён", "Telegram: лента в админке")}
            </div>
          )}
          <div className="space-y-1 border-t border-white/10 pt-3">
            <a href="/demo" target="_blank" className="flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-semibold hover:bg-white/5 hover:text-white"><ExternalLink className="size-4" /> Демо: Авито + Telegram</a>
            <a href="/bitrix" target="_blank" className="flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-semibold hover:bg-white/5 hover:text-white"><Building2 className="size-4" /> CRM-эмулятор</a>
            <button onClick={logout} className="flex w-full items-center gap-3 rounded-xl px-3 py-2 text-sm font-semibold hover:bg-white/5 hover:text-white"><LogOut className="size-4" /> Выйти</button>
          </div>
        </aside>
        {open && <div className="fixed inset-0 z-30 bg-black/40 lg:hidden" onClick={() => setOpen(false)} />}
        <div className="sticky top-0 z-20 flex items-center gap-3 border-b border-line bg-white/90 px-4 py-3 backdrop-blur lg:hidden">
          <button onClick={() => setOpen(true)} className="grid size-10 place-items-center rounded-xl border border-line"><Menu className="size-5" /></button>
          <Logo />
        </div>
        <main className="page-in mx-auto max-w-[1360px] p-4 sm:p-7" key={loc.pathname.split("/").slice(0, 3).join("/")}>
          <Outlet />
        </main>
      </div>
    </SysCtx.Provider>
  );
}
