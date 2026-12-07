/** Иллюстрации объявлений эмулятора: простая плоская мебель в SVG (без внешних картинок). */
const BG: Record<string, [string, string]> = {
  wardrobe: ["#e0f2fe", "#bae6fd"], kitchen: ["#fef3c7", "#fde68a"], table: ["#ffedd5", "#fed7aa"],
  dresser: ["#ede9fe", "#ddd6fe"], bed: ["#dcfce7", "#bbf7d0"], bunk: ["#fce7f3", "#fbcfe8"],
};

function Shape({ k }: { k: string }) {
  const wood = "#b7794b", dark = "#7c4a2a", light = "#f8fafc", line = "#334155";
  switch (k) {
    case "wardrobe":
      return (<g><rect x="22" y="12" width="56" height="74" rx="3" fill={wood} /><rect x="25" y="15" width="24.5" height="68" rx="2" fill="#cfe8f7" stroke="#94b8cc" /><rect x="50.5" y="15" width="24.5" height="68" rx="2" fill="#d9eef9" stroke="#94b8cc" /><path d="M30 22l10 14M33 20l12 17" stroke="#fff" strokeWidth="2" opacity=".7" /><rect x="22" y="86" width="56" height="4" fill={dark} /></g>);
    case "kitchen":
      return (<g><rect x="12" y="16" width="76" height="20" rx="2" fill={light} stroke={line} strokeWidth="1.2" /><path d="M31 16v20M50 16v20M69 16v20" stroke={line} strokeWidth="1.2" /><rect x="12" y="52" width="76" height="4" fill={dark} /><rect x="12" y="56" width="76" height="30" rx="2" fill={light} stroke={line} strokeWidth="1.2" /><path d="M37 56v30M62 56v30" stroke={line} strokeWidth="1.2" /><rect x="40" y="44" width="10" height="8" rx="1" fill="#94a3b8" /><circle cx="24" cy="71" r="1.6" fill={line} /><circle cx="49" cy="71" r="1.6" fill={line} /><circle cx="75" cy="71" r="1.6" fill={line} /></g>);
    case "table":
      return (<g><rect x="12" y="40" width="76" height="8" rx="2" fill={wood} /><rect x="18" y="48" width="5" height="36" fill={dark} /><rect x="77" y="48" width="5" height="36" fill={dark} /><rect x="30" y="48" width="40" height="5" fill={dark} opacity=".6" /><ellipse cx="50" cy="36" rx="9" ry="3" fill="#e2e8f0" /><rect x="47" y="26" width="6" height="10" rx="2" fill="#86efac" /></g>);
    case "dresser":
      return (<g><rect x="20" y="22" width="60" height="60" rx="3" fill={light} stroke={line} strokeWidth="1.2" />{[0, 1, 2, 3].map((i) => (<g key={i}><rect x="24" y={26 + i * 14} width="52" height="11" rx="1.5" fill="#fff" stroke="#cbd5e1" /><rect x="44" y={30 + i * 14} width="12" height="2.6" rx="1.3" fill="#94a3b8" /></g>))}<rect x="24" y="82" width="4" height="6" fill={line} /><rect x="72" y="82" width="4" height="6" fill={line} /></g>);
    case "bed":
      return (<g><rect x="10" y="30" width="12" height="52" rx="3" fill={wood} /><rect x="14" y="52" width="76" height="16" rx="3" fill={light} stroke="#cbd5e1" /><rect x="22" y="44" width="18" height="10" rx="4" fill="#fff" stroke="#cbd5e1" /><rect x="42" y="50" width="48" height="10" rx="3" fill="#93c5fd" /><rect x="14" y="68" width="76" height="8" rx="2" fill={dark} /><rect x="16" y="76" width="4" height="8" fill={dark} /><rect x="84" y="76" width="4" height="8" fill={dark} /></g>);
    default:
      return (<g><rect x="18" y="14" width="5" height="74" fill={wood} /><rect x="77" y="14" width="5" height="74" fill={wood} /><rect x="23" y="30" width="54" height="8" rx="2" fill="#a7f3d0" /><rect x="23" y="38" width="54" height="4" fill={dark} /><rect x="23" y="66" width="54" height="8" rx="2" fill="#fbcfe8" /><rect x="23" y="74" width="54" height="4" fill={dark} /><path d="M66 42v24M74 42v24M66 48h8M66 55h8M66 62h8" stroke={dark} strokeWidth="2" /></g>);
  }
}

export default function ItemArt({ kind, className = "size-14" }: { kind: string; className?: string }) {
  const [a, b] = BG[kind] ?? BG.wardrobe;
  const id = `ia-${kind}`;
  return (
    <svg viewBox="0 0 100 100" className={`${className} rounded-xl`} aria-hidden>
      <defs><linearGradient id={id} x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor={a} /><stop offset="1" stopColor={b} /></linearGradient></defs>
      <rect width="100" height="100" fill={`url(#${id})`} />
      <Shape k={kind} />
    </svg>
  );
}
