import { Link } from "react-router";
import AvitoChat from "../components/AvitoChat";

export default function Avito() {
  return (
    <div className="flex h-screen flex-col bg-[#eef1f6] p-0 sm:p-5">
      <div className="mx-auto flex min-h-0 w-full max-w-[1200px] flex-1 flex-col overflow-hidden sm:rounded-3xl sm:border sm:border-line sm:shadow-[var(--shadow-card)]">
        <AvitoChat />
      </div>
      <div className="mx-auto mt-3 hidden text-xs text-slate-400 sm:block">
        Эмулятор Авито для демонстрации LeadBridge · <Link to="/demo" className="font-bold text-slate-500 hover:text-ink">демо с Telegram</Link> · <Link to="/admin" className="font-bold text-slate-500 hover:text-ink">админка</Link>
      </div>
    </div>
  );
}
