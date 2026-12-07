/** Условный знак «доски объявлений» для эмулятора (свой значок, не логотип Авито). */
export default function AvitoMark({ className = "h-7" }: { className?: string }) {
  return (
    <span className={`flex items-center gap-2 ${className}`}>
      <svg viewBox="0 0 40 40" className="h-full" aria-hidden>
        <rect width="40" height="40" rx="11" fill="#00aaff" />
        <path d="M11 13h18a3 3 0 0 1 3 3v9a3 3 0 0 1-3 3H19l-6 5v-5h-2a3 3 0 0 1-3-3v-9a3 3 0 0 1 3-3z" fill="#fff" />
        <circle cx="15" cy="20.5" r="1.8" fill="#00aaff" /><circle cx="20" cy="20.5" r="1.8" fill="#00aaff" /><circle cx="25" cy="20.5" r="1.8" fill="#00aaff" />
      </svg>
      <span className="text-[19px] font-extrabold tracking-tight text-slate-900">Авито<span className="ml-1.5 rounded-md bg-slate-900 px-1.5 py-0.5 align-middle text-[10px] font-extrabold uppercase tracking-wider text-white">эмулятор</span></span>
    </span>
  );
}
