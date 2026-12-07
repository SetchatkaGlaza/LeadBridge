export function LogoMark({ className = "size-9" }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" className={className} aria-hidden>
      <defs>
        <linearGradient id="lbg" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#22d3ee" /><stop offset=".5" stopColor="#3b82f6" /><stop offset="1" stopColor="#a855f7" />
        </linearGradient>
      </defs>
      <rect width="64" height="64" rx="16" fill="url(#lbg)" />
      <path d="M12 40c8 0 10-16 20-16s12 16 20 16" fill="none" stroke="#fff" strokeWidth="5" strokeLinecap="round" />
      <circle cx="12" cy="40" r="5" fill="#fff" />
      <circle cx="52" cy="40" r="5" fill="#fff" />
    </svg>
  );
}

export function Logo({ dark = false }: { dark?: boolean }) {
  return (
    <span className="flex items-center gap-2.5">
      <LogoMark />
      <span className={`text-[19px] font-extrabold tracking-tight ${dark ? "text-white" : "text-slate-900"}`}>Lead<span className="brand-text">Bridge</span></span>
    </span>
  );
}
